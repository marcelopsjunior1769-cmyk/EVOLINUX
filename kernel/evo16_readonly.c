// SPDX-License-Identifier: GPL-2.0-only
/*
 * Experimental EVO 16 UAC2 read transport. This is not a USB interface driver:
 * it never binds, claims, detaches or requests reset/configuration/firmware
 * operations. Ordinary USB runtime-PM recovery remains usbcore's responsibility.
 * Only allowlisted class/interface requests can reach endpoint zero.
 *
 * USB lifecycle/PM API references: Linux v6.8 drivers/usb/core/{usb,driver,
 * message}.c. The AudioControl descriptor and entity IDs were supplied by the
 * user's EVO 16. EU58 selector meanings are an external protocol reference,
 * not a verified property of that firmware: USB stalls remain real errors.
 */

#include <linux/build_bug.h>
#include <linux/compat.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/pm_runtime.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/usb.h>
#include <linux/usb/audio.h>

#include "evo16_bridge_uapi.h"

#define EVO16_UAC2_CUR 1
#ifdef EVO16_ROUTE_TEST
#define EVO16_ROUTE_READ_CHANNELS 8
#else
/* The default build retains only the original 3/4 route read. */
#define EVO16_ROUTE_READ_CHANNELS 4
#endif

/* Serializes our clients, but does not replace ALSA's own control locks. */
static DEFINE_MUTEX(evo16_request_lock);

struct evo16_lookup {
	u32 bus_number;
	u32 device_number;
	struct usb_device *udev;
};

static bool evo16_matches(struct usb_device *udev,
			 const struct evo16_lookup *lookup)
{
	return udev->bus &&
		le16_to_cpu(udev->descriptor.idVendor) == EVO16_USB_VENDOR_ID &&
		le16_to_cpu(udev->descriptor.idProduct) == EVO16_USB_PRODUCT_ID &&
		udev->bus->busnum == lookup->bus_number &&
		udev->devnum == lookup->device_number;
}

static int evo16_find_device(struct usb_device *udev, void *data)
{
	struct evo16_lookup *lookup = data;

	if (!evo16_matches(udev, lookup))
		return 0;
	lookup->udev = usb_get_dev(udev);
	return 1;
}

/* Only explicit read candidates may reach the device. */
static int evo16_validate_request(const struct evo16_readonly_request *req)
{
	if (!req->bus_number || !req->device_number || req->device_number > 127 ||
	    req->interface_number != 0 || req->request != EVO16_UAC2_CUR ||
	    req->timeout_ms != 1000 || req->configuration != 1 || req->reserved)
		return -EINVAL;
	if (req->unit_id == 0x33 && req->selector == 6 &&
#ifdef EVO16_ROUTE_TEST
	    req->bcd_device == 0x0130 &&
#else
	    req->channel >= 2 &&
#endif
	    (req->channel < EVO16_ROUTE_READ_CHANNELS) && req->length == 1)
		return 0;
	if (req->unit_id == 54 && req->selector == 18 &&
	    req->channel == 0 && req->length == 2)
		return 0;
	if (req->unit_id == 58 && req->length == 4 &&
	    (((req->selector == 0 || req->selector == 3) && req->channel < 8) ||
	     (req->selector == 4 && req->channel < 2)))
		return 0;
	return -EOPNOTSUPP;
}

static int evo16_transfer(struct evo16_readonly_request *req, bool write)
{
	struct evo16_lookup lookup = {
		.bus_number = req->bus_number,
		.device_number = req->device_number,
	};
	struct usb_interface *intf = NULL;
	struct usb_interface_descriptor *desc;
	struct usb_device *udev;
	void *buffer;
	int ret;

	buffer = kzalloc(req->length, GFP_KERNEL);
	if (!buffer)
		return -ENOMEM;

	usb_for_each_dev(&lookup, evo16_find_device);
	udev = lookup.udev;
	if (!udev) {
		ret = -ENODEV;
		goto out_buffer;
	}

	ret = usb_lock_device_interruptible(udev);
	if (ret)
		goto out_device;

	/* A retained reference does not establish that hardware is still present. */
	if (!evo16_matches(udev, &lookup) ||
	    !device_is_registered(&udev->dev) || !udev->authorized ||
	    (udev->state != USB_STATE_CONFIGURED &&
	     udev->state != USB_STATE_SUSPENDED)) {
		ret = -ENODEV;
		goto out_unlock;
	}

	/*
	 * Same parent-device PM lifetime as usbcore's internal autoresume path.
	 * usb_autoresume_device() itself is not exported to external modules.
	 * This temporary reference preserves the existing autosuspend policy.
	 */
	ret = pm_runtime_resume_and_get(&udev->dev);
	if (ret < 0)
		goto out_unlock;

	if (udev->state != USB_STATE_CONFIGURED || !udev->actconfig ||
	    udev->actconfig->desc.bConfigurationValue != req->configuration ||
	    le16_to_cpu(udev->descriptor.bcdDevice) != req->bcd_device) {
		ret = -ENODEV;
		goto out_pm;
	}

	intf = usb_ifnum_to_if(udev, req->interface_number);
	if (!intf) {
		ret = -ENODEV;
		goto out_pm;
	}
	usb_get_intf(intf);
	if (!device_is_registered(&intf->dev) || !intf->authorized ||
	    !intf->cur_altsetting) {
		ret = -ENODEV;
		goto out_interface;
	}
	desc = &intf->cur_altsetting->desc;
	if (desc->bInterfaceNumber != req->interface_number ||
	    desc->bInterfaceClass != USB_CLASS_AUDIO ||
	    desc->bInterfaceSubClass != USB_SUBCLASS_AUDIOCONTROL ||
	    desc->bInterfaceProtocol != UAC_VERSION_2) {
		ret = -EINVAL;
		goto out_interface;
	}

	/* Hardcoded IN/class/interface; no caller-supplied request-type byte. */
	ret = usb_control_msg(udev, usb_rcvctrlpipe(udev, 0), req->request,
			      USB_DIR_IN | USB_TYPE_CLASS | USB_RECIP_INTERFACE,
			      (req->selector << 8) | req->channel,
			      (req->unit_id << 8) | desc->bInterfaceNumber,
			      buffer, req->length, req->timeout_ms);
#ifdef EVO16_ROUTE_TEST
	if (write) {
		if (ret < 0)
			goto out_interface;
		if (ret != 1 || *(u8 *)buffer != req->data[0]) {
			ret = -EAGAIN;
			goto out_interface;
		}
		*(u8 *)buffer = req->data[1];
		ret = usb_control_msg(udev, usb_sndctrlpipe(udev, 0), req->request,
				      USB_DIR_OUT | USB_TYPE_CLASS | USB_RECIP_INTERFACE,
				      (req->selector << 8) | req->channel,
				      (req->unit_id << 8) | desc->bInterfaceNumber,
				      buffer, req->length, req->timeout_ms);
		if (ret >= 0)
			ret = ret == 1 ? 0 : -EIO;
		goto out_interface;
	}
#endif
	if (ret >= 0) {
		if (ret > req->length) {
			ret = -EOVERFLOW;
		} else {
			req->actual_length = ret;
			memcpy(req->data, buffer, ret);
			ret = 0;
		}
	}

out_interface:
	usb_put_intf(intf);
out_pm:
	usb_mark_last_busy(udev);
	pm_runtime_put_sync_autosuspend(&udev->dev);
out_unlock:
	usb_unlock_device(udev);
out_device:
	usb_put_dev(udev);
out_buffer:
	kfree(buffer);
	return ret;
}

#ifdef EVO16_ROUTE_TEST
static bool evo16_valid_route_change(const struct evo16_readonly_request *req)
{
	u8 daw = req->channel;
	u8 parity = daw % 2;
	u8 original;

	if (req->unit_id != 0x33 || req->selector != 6 || daw >= 8)
		return false;
	if (req->data[0] == daw)
		original = req->data[1];
	else if (req->data[1] == daw)
		original = req->data[0];
	else
		return false;

	/* CUE A–D, MAIN MIX, ALT SPK and the 43/44 pair observed on 5–8. */
	return (original >= 0x32 && original <= 0x39 && original % 2 == parity) ||
	       original == 0x3f + parity || original == 0x41 + parity ||
	       (daw >= 4 && original == 0x43 + parity);
}
#endif

static long evo16_ioctl(struct file *file, unsigned int command,
			unsigned long argument)
{
	struct evo16_readonly_request *req;
	void __user *user = (void __user *)argument;
	int ret;
	bool write = false;
#ifdef EVO16_ROUTE_TEST
	write = command == EVO16_ROUTE_COMPARE_WRITE_IOCTL;
	if (write && !(file->f_mode & FMODE_WRITE))
		return -EBADF;
#endif

	if (command != EVO16_READONLY_IOCTL && !write)
		return -ENOTTY;
	req = kzalloc(sizeof(*req), GFP_KERNEL);
	if (!req)
		return -ENOMEM;
	if (copy_from_user(req, user, sizeof(*req))) {
		ret = -EFAULT;
		goto out;
	}
	ret = evo16_validate_request(req);
	if (ret)
		goto out;
#ifdef EVO16_ROUTE_TEST
	if (write && !evo16_valid_route_change(req)) {
		ret = -EOPNOTSUPP;
		goto out;
	}
#endif
	if (!write) {
		req->actual_length = 0;
		memset(req->data, 0, sizeof(req->data));
	}

	ret = mutex_lock_interruptible(&evo16_request_lock);
	if (ret)
		goto out;
	ret = evo16_transfer(req, write);
	mutex_unlock(&evo16_request_lock);
	if (!ret && !write && copy_to_user(user, req, sizeof(*req)))
		ret = -EFAULT;
out:
	kfree(req);
	return ret;
}

static const struct file_operations evo16_fops = {
	.owner = THIS_MODULE,
	.open = nonseekable_open,
	.unlocked_ioctl = evo16_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = compat_ptr_ioctl,
#endif
};

static struct miscdevice evo16_misc = {
	.minor = MISC_DYNAMIC_MINOR,
#ifdef EVO16_ROUTE_TEST
	.name = "evo16-route-test",
#else
	.name = "evo16-readonly",
#endif
	.fops = &evo16_fops,
	.mode = 0600,
};

static int __init evo16_init(void)
{
	BUILD_BUG_ON(sizeof(struct evo16_readonly_request) != 4124);
	return misc_register(&evo16_misc);
}

static void __exit evo16_exit(void)
{
	misc_deregister(&evo16_misc);
}

module_init(evo16_init);
module_exit(evo16_exit);
#ifdef EVO16_ROUTE_TEST
MODULE_VERSION("2-route-test");
#else
MODULE_VERSION("2-route34");
#endif
MODULE_LICENSE("GPL");
MODULE_AUTHOR("EVOLINUX contributors");
#ifdef EVO16_ROUTE_TEST
MODULE_DESCRIPTION("Audient EVO 16 output 3/4 route test");
#else
MODULE_DESCRIPTION("Experimental read-only Audient EVO 16 UAC2 bridge");
#endif

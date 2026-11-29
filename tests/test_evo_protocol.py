import csv
import logging
import math
from pathlib import Path
import unittest

from evolinux.evo_protocol import (Request, Route, coefficient_request, estimate_coefficients,
                          q88_decode, q88_encode, state_queries)

from evolinux.phase2 import BUSES, destinations, load_map

ROOT = Path(__file__).resolve().parent / "fixtures" / "phase2"


def records(capture):
    with (ROOT / "references" / (capture + ".tsv")).open(newline="") as stream:
        return {int(row["frame"]): row for row in csv.DictReader(stream, delimiter="\t")}


class ProtocolTests(unittest.TestCase):
    def test_reference_setups_and_responses(self):
        seen = 0
        for path in sorted((ROOT / "references").glob("*.tsv")):
            for row in records(path.stem).values():
                with self.subTest(capture=path.stem, frame=row["frame"]):
                    raw = bytes.fromhex(row["setup"])
                    request = Request.decode(raw)
                    self.assertEqual(request.encode(), raw)
                    status = int(row["status"], 16)
                    response = bytes.fromhex(row["in_hex"])
                    if status == 0:
                        self.assertEqual(request.check_response(status, response), response)
                    if request.request_type == 0x21:
                        body = bytes.fromhex(row["out_hex"])
                        self.assertEqual(request.outgoing(body), raw + body)
                    seen += 1
        self.assertEqual(seen, 2137)

    def test_all_mixer_addresses(self):
        capture = records("pc1-auto-evo16")
        audit = load_map("evidence_audit")
        addresses = set()
        for cell in audit["mixer_cells"]:
            bus, side = cell["bus_slot"].rsplit(" ", 1)
            request = coefficient_request(cell["channel"], BUSES.index(bus), "LR".index(side))
            self.assertEqual(request.encode().hex(), capture[int(cell["bulk_frame"])]["setup"])
            addresses.add((request.index, request.value))
        self.assertEqual(len(addresses), 340)

    def test_confirmed_routes(self):
        audit = load_map("evidence_audit")
        captures = {}
        confirmed = 0
        for route in audit["routes"]:
            if route["status"] != "confirmed_logical":
                continue
            name = route["capture"]
            if name not in captures:
                captures[name] = records(name)
            for value, payload, frame in zip(route["wValue"], route["observed_payload"], route["frames"]):
                record = captures[name][frame]
                self.assertEqual(int(record["status"], 16), 0)
                wire = Route(int(value, 16) - 0x0600, int(payload, 16)).encode()
                self.assertEqual(wire.hex(), record["setup"] + record["out_hex"])
            confirmed += 1
        self.assertEqual(confirmed, 62)

    def test_packaged_maps_and_destinations(self):
        protocol = load_map("protocol_map")
        self.assertEqual(len(protocol["mixer_state_channels"]), 34)
        routes = load_map("routing_matrix")["routes"]
        labels = list(destinations())
        self.assertEqual(len(labels), 14)
        self.assertEqual(labels[4][1], "Fone • linha 1")
        self.assertIn("candidata", labels[5][3])
        self.assertEqual(labels[6][1:3], ("ADAT 1 • 1/2", "0x060c / 0x060d"))
        self.assertEqual(labels[-1][1:3], ("ADAT 2 • 7/8", "0x061a / 0x061b"))
        evidence = load_map("evidence_audit")
        self.assertEqual(sum(row["status"] == "probable_payload" for row in evidence["routes"]), 34)
        self.assertEqual(sum(cell["status"] == "confirmed_isolated" for cell in evidence["mixer_cells"]), 30)
        for row in evidence["routes"]:
            route = next(r for r in routes if (r["page"], r["row"]) == (row["page"], row["row"]))
            self.assertEqual(row["wValue"], route["wValue"])
            self.assertFalse(row["physical_signal_validated"])
            if row["status"] == "confirmed_logical":
                self.assertEqual(row["observed_payload"], route["sources"][row["source"]]["payload_hex"])
            else:
                self.assertIsNone(route["sources"][row["source"]])
        self.assertTrue(all(value is None for value in load_map("output_map")["linux"].values()))

    def test_observed_queries(self):
        capture = records("main-wheel-evo16")
        for request in state_queries():
            matches = [row for row in capture.values() if row["setup"] == request.encode().hex()]
            self.assertTrue(matches)
            row = matches[0]
            request.check_response(int(row["status"], 16), bytes.fromhex(row["in_hex"]))

    def test_q88_and_capture(self):
        capture = records("pc1-auto-evo16")
        for frame, level in ((12179, -21), (21061, -31), (29949, -11)):
            payload = bytes.fromhex(capture[frame]["out_hex"])
            self.assertEqual(q88_encode(level), payload)
            self.assertEqual(q88_decode(payload), level)
        self.assertEqual(q88_encode(-math.inf), b"\x00\x80")
        self.assertEqual(q88_decode(b"\x00\x80"), -math.inf)
        self.assertEqual(estimate_coefficients(-5, 0), (-5, -math.inf))

    def test_invalid_values_and_responses(self):
        for value in (float("nan"), float("inf"), -128, 128):
            with self.assertRaises(ValueError):
                q88_encode(value)
        with self.assertRaises(ValueError):
            Route(28, 1).encode()
        with self.assertRaises(ValueError):
            coefficient_request(34, 0, 0)
        with self.assertRaises(ValueError):
            Request.decode(b"\x00")
        with self.assertLogs("evolinux.evo_protocol", logging.WARNING):
            with self.assertRaises(ValueError):
                state_queries()[0].check_response(0, b"")
            with self.assertRaises(ValueError):
                state_queries()[0].check_response(1, b"\x00" * 4)


if __name__ == "__main__":
    unittest.main()

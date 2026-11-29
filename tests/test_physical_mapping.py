import unittest
from evolinux.physical_mapping import mapping_rows
from evolinux.outputs import OutputController, PipeWireExecutor


class MappingTests(unittest.TestCase):
    def test_all_channels_and_connectors_have_evidence_and_no_assumed_assignment(self):
        rows = mapping_rows()
        self.assertEqual(len(rows), 36)
        self.assertEqual([r.target for r in rows[:24]], [f'AUX{i}' for i in range(24)])
        self.assertTrue(all(r.evidence for r in rows))
        for row in rows[24:]:
            self.assertIn('desconhecido', row.logical)
            self.assertIn('confirmad', row.status)
        self.assertEqual([r.target for r in rows[32:34]], ['Fone 1', 'Fone 2'])

    def test_documentary_inventory_does_not_authorize_real_outputs(self):
        mapping_rows()
        self.assertTrue(all(not m.confirmed and m.logical is None
                            for m in OutputController().mappings))
        with self.assertRaises(PermissionError):
            PipeWireExecutor().execute(None, None, authorized=True)

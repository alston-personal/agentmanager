import unittest
from pathlib import PurePosixPath

import yaml

from scripts import persona_agent_registry as registry


class TestHenCapabilityInheritance(unittest.TestCase):
    def test_hen_inherits_observation_with_own_state_sources(self):
        agents = {row["agent_id"]: row for row in registry.agents()}
        hen = agents["persona.hen"]
        mio = agents["persona.mio"]
        self.assertIn("social.threads.observe", mio["capabilities"])
        self.assertEqual(hen["capabilities"], ["social.threads.observe"])

        manifest = yaml.safe_load((registry.ROOT / hen["path"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest["capability_inheritance"]["from"], mio["agent_id"])
        state_root = PurePosixPath("agent-data/personas/market-learner")
        for source in manifest["core"].values():
            self.assertIn(state_root, PurePosixPath(source).parents)
        self.assertEqual(manifest["persona_profile"]["account"]["username"], "hen199411")

    def test_reply_provider_reuse_does_not_inherit_write_authority(self):
        agents = {row["agent_id"]: row for row in registry.agents()}
        hen = agents["persona.hen"]
        self.assertNotIn("social.threads.reply", hen["capabilities"])
        self.assertEqual(hen["inherited_threads_reply_provider"], {
            "from": "persona.mio",
            "provider": "agentos.social_runtime",
            "expected_username": "hen199411",
            "requires_independent_account_binding": True,
            "execution_authorized": False,
        })

    def test_reply_provider_reuse_requires_child_threads_identity(self):
        child = {
            "agent_id": "persona.child",
            "persona_lineage": {"parent_agent_id": "persona.mio"},
        }
        with self.assertRaisesRegex(ValueError, "Independent Threads identity required"):
            registry.threads_reply_provider(child, {"agent_id": "persona.mio"})

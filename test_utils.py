import unittest

from utils import flatten_scene_narrations, parse_json_response


class UtilsTestCase(unittest.TestCase):
    def test_flatten_scene_narrations_preserves_scene_order(self) -> None:
        scene_payload = {
            "scenes": [
                {"narration": "First scene narration."},
                {"narration": "Second scene narration."},
                {"narration": "Third scene narration."},
            ]
        }

        self.assertEqual(
            flatten_scene_narrations(scene_payload),
            "First scene narration.\n\nSecond scene narration.\n\nThird scene narration.",
        )

    def test_parse_json_response_ignores_bracketed_noise_before_json(self) -> None:
        response_text = """Here are the results [1] [2]

        {
          "topic_frame": "Example topic",
          "key_facts": ["Fact one", "Fact two"]
        }
        """

        parsed = parse_json_response(response_text)

        self.assertEqual(parsed["topic_frame"], "Example topic")
        self.assertEqual(parsed["key_facts"][1], "Fact two")


if __name__ == "__main__":
    unittest.main()

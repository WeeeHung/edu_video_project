import unittest

from timing import build_ass, build_timeline, ensure_caption_chunks


class TimingTestCase(unittest.TestCase):
    def test_ensure_caption_chunks_rebalances_long_chunks(self) -> None:
        chunks = ensure_caption_chunks(["This is a longer chunk for viral captions"], narration="")
        self.assertEqual(chunks, ["This is a longer", "chunk for viral captions"])
        self.assertTrue(all(len(chunk.split()) <= 4 for chunk in chunks))

    def test_build_timeline_uses_word_level_transcript_alignment(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Hook",
                    "filename": "scene_01.png",
                    "narration": "This is a test caption",
                    "caption_chunks": ["This is a test", "caption"],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "This", "start": 0.0, "end": 0.2},
                {"word": "is", "start": 0.2, "end": 0.35},
                {"word": "a", "start": 0.35, "end": 0.45},
                {"word": "test", "start": 0.45, "end": 0.8},
                {"word": "caption", "start": 0.8, "end": 1.2},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.2, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcription_words")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][0]["end_seconds"], 0.8)
        self.assertEqual(timeline["captions"][0]["words"][2]["text"], "a")
        self.assertEqual(timeline["captions"][0]["words"][2]["start_seconds"], 0.35)
        self.assertEqual(timeline["captions"][1]["text"], "caption")
        self.assertEqual(timeline["captions"][1]["words"][0]["end_seconds"], 1.2)

    def test_build_ass_highlights_each_word_in_turn(self) -> None:
        ass = build_ass(
            [
                {
                    "index": 1,
                    "text": "hello world",
                    "start_seconds": 0.0,
                    "end_seconds": 0.8,
                    "words": [
                        {"text": "hello", "start_seconds": 0.0, "end_seconds": 0.4},
                        {"text": "world", "start_seconds": 0.4, "end_seconds": 0.8},
                    ],
                }
            ]
        )

        self.assertIn("[Events]", ass)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:00.40,Caption", ass)
        self.assertIn(r"{\c&H0000FFFF&\b1}hello{\r} world", ass)
        self.assertIn(r"hello {\c&H0000FFFF&\b1}world{\r}", ass)


if __name__ == "__main__":
    unittest.main()

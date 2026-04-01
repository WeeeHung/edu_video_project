import unittest

from timing import _karaoke_breakpoints, build_ass, build_srt, build_timeline, ensure_caption_chunks


class TimingTestCase(unittest.TestCase):
    def test_ensure_caption_chunks_rebalances_long_chunks(self) -> None:
        chunks = ensure_caption_chunks(["This is a longer chunk for viral captions"], narration="")
        self.assertEqual(chunks, ["This is a longer chunk", "for viral captions"])
        self.assertTrue(all(len(chunk.split()) <= 6 for chunk in chunks))

    def test_ensure_caption_chunks_avoids_weak_word_endings(self) -> None:
        chunks = ensure_caption_chunks(["Ever wonder how a simple college project became famous"], narration="")
        self.assertEqual(chunks, ["Ever wonder how a simple", "college project", "became famous"])
        self.assertNotEqual(chunks[0].split()[-1], "a")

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

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][-1]["end_seconds"], 1.2)
        self.assertEqual(timeline["captions"][0]["words"][2]["text"], "a")
        self.assertEqual(timeline["captions"][0]["words"][2]["start_seconds"], 0.35)
        self.assertEqual(timeline["captions"][-1]["text"], "This is a test caption")
        self.assertEqual(timeline["captions"][-1]["words"][-1]["end_seconds"], 1.2)

    def test_build_timeline_ignores_paraphrased_caption_chunks_when_transcript_exists(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Ads",
                    "filename": "scene_01.png",
                    "narration": "It grew fast by using ads targeted to users.",
                    "caption_chunks": ["It grew fast using", "ads targeted to users."],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "It", "start": 0.0, "end": 0.1},
                {"word": "grew", "start": 0.1, "end": 0.3},
                {"word": "fast", "start": 0.3, "end": 0.5},
                {"word": "by", "start": 0.5, "end": 0.6},
                {"word": "using", "start": 0.6, "end": 0.9},
                {"word": "ads", "start": 0.9, "end": 1.1},
                {"word": "targeted", "start": 1.1, "end": 1.4},
                {"word": "to", "start": 1.4, "end": 1.5},
                {"word": "users", "start": 1.5, "end": 1.8},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.8, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(
            [caption["text"] for caption in timeline["captions"]],
            ["It grew fast by using ads", "targeted to users"],
        )
        self.assertEqual(timeline["captions"][1]["words"][0]["start_seconds"], 1.1)

    def test_build_timeline_tolerates_possessive_transcript_variants(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "History",
                    "filename": "scene_01.png",
                    "narration": "Microsoft started by spotting a chance.",
                    "caption_chunks": ["Microsoft started by", "spotting a chance."],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "Microsoft's", "start": 0.0, "end": 0.2},
                {"word": "started", "start": 0.2, "end": 0.4},
                {"word": "by", "start": 0.4, "end": 0.5},
                {"word": "spotting", "start": 0.5, "end": 0.8},
                {"word": "a", "start": 0.8, "end": 0.9},
                {"word": "chance", "start": 0.9, "end": 1.2},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.2, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["captions"][0]["words"][0]["text"], "Microsoft's")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][-1]["end_seconds"], 1.2)

    def test_build_timeline_tolerates_diacritic_transcript_variants(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Hook",
                    "filename": "scene_01.png",
                    "narration": "Ever wonder how your credit card works?",
                    "caption_chunks": ["Ever wonder how your", "credit card works?"],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "Èver", "start": 0.0, "end": 0.2},
                {"word": "wonder", "start": 0.2, "end": 0.4},
                {"word": "how", "start": 0.4, "end": 0.5},
                {"word": "your", "start": 0.5, "end": 0.7},
                {"word": "credit", "start": 0.7, "end": 0.9},
                {"word": "card", "start": 0.9, "end": 1.1},
                {"word": "works", "start": 1.1, "end": 1.4},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.4, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][-1]["end_seconds"], 1.4)

    def test_build_timeline_tolerates_quote_wrapped_caption_words(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Art",
                    "filename": "scene_01.png",
                    "narration": "'Fountain' shifted the zero point.",
                    "caption_chunks": ["'Fountain' shifted", "the 'zero point"],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "fountain", "start": 0.0, "end": 0.3},
                {"word": "shifted", "start": 0.3, "end": 0.6},
                {"word": "the", "start": 0.6, "end": 0.7},
                {"word": "zero", "start": 0.7, "end": 0.9},
                {"word": "point", "start": 0.9, "end": 1.1},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.1, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][1]["start_seconds"], 0.7)

    def test_build_timeline_tolerates_merged_transcript_tokens(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Art",
                    "filename": "scene_01.png",
                    "narration": "Black Square teaches us.",
                    "caption_chunks": ["Black Square teaches", "us."],
                }
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "ELIPEBlack", "start": 0.0, "end": 0.3},
                {"word": "Square", "start": 0.3, "end": 0.6},
                {"word": "teaches", "start": 0.6, "end": 0.9},
                {"word": "us", "start": 0.9, "end": 1.1},
            ]
        }

        timeline = build_timeline(scene_payload, audio_duration=1.1, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][0]["words"][0]["text"], "ELIPEBlack")
        self.assertEqual(timeline["captions"][-1]["end_seconds"], 1.1)

    def test_build_timeline_uses_transcript_words_without_matching(self) -> None:
        scene_payload = {
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Hook",
                    "filename": "scene_01.png",
                    "narration": "Jeff Bezos started Amazon in 1994.",
                    "caption_chunks": ["Jeff Bezos started", "Amazon in 1994."],
                },
                {
                    "scene_number": 2,
                    "title": "Scale",
                    "filename": "scene_02.png",
                    "narration": "It grew into an everything store.",
                    "caption_chunks": ["It grew into", "an everything store."],
                },
            ]
        }
        transcript_payload = {
            "words": [
                {"word": "Geoff", "start": 0.0, "end": 0.4},
                {"word": "Bezos", "start": 0.4, "end": 0.8},
                {"word": "started", "start": 0.8, "end": 1.1},
                {"word": "Amazon", "start": 1.1, "end": 1.4},
                {"word": "in", "start": 1.4, "end": 1.5},
                {"word": "1994", "start": 1.5, "end": 2.0},
                {"word": "It", "start": 2.0, "end": 2.2},
                {"word": "grew", "start": 2.2, "end": 2.5},
                {"word": "into", "start": 2.5, "end": 2.8},
                {"word": "an", "start": 2.8, "end": 2.9},
                {"word": "everything", "start": 2.9, "end": 3.3},
                {"word": "store", "start": 3.3, "end": 3.8},
            ],
            "segments": [
                {"text": "Geoff Bezos started Amazon in 1994. It grew into", "start": 0.0, "end": 2.8},
                {"text": "It grew into an everything store.", "start": 2.0, "end": 3.8},
            ],
        }

        timeline = build_timeline(scene_payload, audio_duration=3.8, transcript_payload=transcript_payload)

        self.assertEqual(timeline["alignment_source"], "transcript_locked")
        self.assertEqual(timeline["scenes"][-1]["end_seconds"], 3.8)
        self.assertEqual(timeline["captions"][0]["start_seconds"], 0.0)
        self.assertEqual(timeline["captions"][-1]["end_seconds"], 3.8)
        self.assertEqual(timeline["captions"][0]["text"], "Geoff Bezos started Amazon")
        self.assertEqual(timeline["captions"][0]["words"][1]["start_seconds"], 0.4)
        self.assertEqual(timeline["captions"][1]["text"], "in 1994 It grew")
        self.assertEqual(timeline["captions"][1]["words"][0]["start_seconds"], 1.4)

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
        # Two words: single visible line + invisible second line (stable height).
        inv = r"{\alpha&HFF&}{\r}\h"
        self.assertIn(r"{\q2}\h\h{\c&H0088FF00&}hello{\r} world\h\h\N" + inv, ass)
        self.assertIn(r"{\q2}\h\hhello {\c&H0088FF00&}world{\r}\h\h\N" + inv, ass)

    def test_karaoke_breakpoints_separate_duplicate_word_starts(self) -> None:
        words = [
            {"text": "a", "start_seconds": 1.0, "end_seconds": 2.0},
            {"text": "b", "start_seconds": 1.0, "end_seconds": 2.0},
        ]
        b = _karaoke_breakpoints(words, 3.0)
        self.assertEqual(len(b), 3)
        self.assertGreater(b[1], b[0])
        self.assertEqual(b[2], 3.0)

    def test_build_ass_second_caption_starts_after_first_ends(self) -> None:
        """Avoid stacking two chunks when the next chunk's first word shares a timestamp with the previous last word."""
        ass = build_ass(
            [
                {
                    "index": 1,
                    "text": "a b",
                    "start_seconds": 0.0,
                    "end_seconds": 0.8,
                    "words": [
                        {"text": "a", "start_seconds": 0.0, "end_seconds": 0.4},
                        {"text": "b", "start_seconds": 0.4, "end_seconds": 0.8},
                    ],
                },
                {
                    "index": 2,
                    "text": "c d",
                    "start_seconds": 0.4,
                    "end_seconds": 1.2,
                    "words": [
                        {"text": "c", "start_seconds": 0.4, "end_seconds": 0.8},
                        {"text": "d", "start_seconds": 0.8, "end_seconds": 1.2},
                    ],
                },
            ]
        )
        # Third Dialogue must begin at 0.80 (after "b"), not 0.40 (would overlap "b").
        self.assertRegex(ass, r"Dialogue: 0,0:00:00\.80,0:00:00\.82,")

    def test_build_ass_and_srt_format_dashes_for_display(self) -> None:
        captions = [
            {
                "index": 1,
                "text": "metaverse—virtual worlds",
                "start_seconds": 0.0,
                "end_seconds": 0.8,
                "words": [
                    {"text": "metaverse—virtual", "start_seconds": 0.0, "end_seconds": 0.4},
                    {"text": "worlds", "start_seconds": 0.4, "end_seconds": 0.8},
                ],
            }
        ]

        ass = build_ass(captions)
        srt = build_srt(captions)

        self.assertIn("metaverse -- virtual", ass)
        self.assertIn("metaverse -- virtual worlds", srt)


if __name__ == "__main__":
    unittest.main()

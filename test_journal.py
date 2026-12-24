import unittest
from datetime import date
from unittest.mock import patch
from journal import (
    day_bounds, parse_play, get_plays, Play, make_message, rank_plays,
    ServiceError, cover_from_metadata, cover_for_winner, spotify_url, link_for_winner,
    publish_journal,
)

DAY = date(2026, 12, 24)
START, END = day_bounds(DAY)
RELEASE = "f1418001-7f1e-46af-bfdb-95faeded8841"
RECORDING = "30d08f4c-d825-4ae1-b79c-44242cddd7c0"
SPOTIFY = "https://open.spotify.com/track/7H7RaiZoTNPwjNLygV4fXQ"
ART = f"https://coverartarchive.org/release/{RELEASE}/32916450708-250.jpg"

def item(timestamp, artist="Artist A", title="Track A"):
    return {"listened_at": timestamp, "track_metadata": {"artist_name": artist, "track_name": title}}

def page(*records):
    return {"payload": {"listens": list(records)}}

class JournalTests(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(END - START, 86400)
        self.assertIsNone(parse_play(item(START-1), START, END))
        self.assertIsNotNone(parse_play(item(START), START, END))
        self.assertIsNotNone(parse_play(item(END-1), START, END))
        self.assertIsNone(parse_play(item(END), START, END))
        self.assertIsNone(parse_play({"track_metadata": {}}, START, END))

    @patch("journal.PAGE_SIZE", 2)
    @patch("journal.request_json")
    def test_pagination(self, mock):
        mock.side_effect = [page(item(END-1),item(START+60)), page(item(START),item(START-1))]
        self.assertEqual(len(get_plays(DAY, "example user")), 3)
        self.assertEqual(mock.call_count, 2)
        self.assertIn("example%20user", mock.call_args.args[1])
        self.assertEqual(mock.call_args.kwargs["params"]["max_ts"], START+60)

    @patch("journal.request_json", return_value=page())
    def test_empty_history(self, mock):
        self.assertEqual(get_plays(DAY, "example"), [])

    @patch("journal.request_json", return_value={"error":"invalid"})
    def test_api_error_is_not_no_plays(self, mock):
        with self.assertRaises(ServiceError):
            get_plays(DAY, "example")

    @patch("journal.PAGE_SIZE", 2)
    @patch("journal.request_json")
    def test_ambiguous_boundary(self, mock):
        mock.return_value = page(item(START+20),item(START+20))
        with self.assertRaises(ServiceError):
            get_plays(DAY, "example")

    def test_rank_and_case_normalization(self):
        plays = [Play("Artist A", "Track A", START), Play("artist a", "track a", START+1),
                 Play("Artist B", "Track B", START+2)]
        message = make_message(DAY, plays)
        self.assertIn("2 recorded plays", message)
        self.assertIn("Total recorded plays: 3", message)
        self.assertIn("Unique tracks: 2", message)
        self.assertIn("Unique artists: 2", message)
        self.assertIn("Source: ListenBrainz", message)

    def test_tie_and_empty(self):
        plays = [Play("A", "X", START), Play("B", "Y", START+1)]
        self.assertIn("tied with 1 other track(s)", make_message(DAY, plays))
        self.assertIn("No listening activity", make_message(DAY, []))

    def test_cover_and_spotify_metadata(self):
        record = item(START)
        record["track_metadata"].update({
            "release_name": "Album A",
            "additional_info": {"spotify_id": SPOTIFY.replace("https:", "http:")},
            "mbid_mapping": {"recording_mbid": RECORDING, "caa_release_mbid": RELEASE, "caa_id": 32916450708},
        })
        play = parse_play(record, START, END)
        self.assertEqual(play.album, "Album A")
        self.assertEqual(play.cover_url, ART)
        self.assertEqual(play.spotify_url, SPOTIFY)
        self.assertEqual(play.track_url, "https://musicbrainz.org/recording/" + RECORDING)

    def test_cover_fallback(self):
        self.assertEqual(cover_from_metadata({}, {"release_mbid": RELEASE}),
                         f"https://coverartarchive.org/release/{RELEASE}/front-250")
        self.assertEqual(cover_from_metadata({}, {}), "")

    def test_cover_for_same_album(self):
        winner = Play("A", "B", START, album="Album A")
        same = Play("A", "B", START+1, album="Album A", cover_url=ART)
        other = Play("A", "B", START+2, album="Different album", cover_url="https://example.org/wrong")
        self.assertEqual(cover_for_winner(winner, [same, other]), ART)
        self.assertEqual(cover_for_winner(winner, [other]), "")

    def test_spotify_url_validation(self):
        self.assertEqual(spotify_url(SPOTIFY+"?si=abc"), SPOTIFY)
        self.assertEqual(spotify_url("https://example.com/track/7H7RaiZoTNPwjNLygV4fXQ"), "")
        record = item(START)
        record["track_metadata"]["mbid_mapping"] = {"url_rels":[{"url":SPOTIFY}]}
        self.assertEqual(parse_play(record, START, END).spotify_url, SPOTIFY)

    def test_link_for_winner(self):
        winner = Play("A","B",START)
        self.assertEqual(link_for_winner(winner,[Play("A","B",START+1,spotify_url=SPOTIFY)]),SPOTIFY)

    @patch("journal.telegram_call", return_value={"message_id": 1})
    def test_photo_and_summary_single_post(self, send):
        self.assertEqual(publish_journal("bot", "channel", "journal", ART), [1])
        self.assertEqual(send.call_args.args[1], "sendPhoto")
        self.assertEqual(send.call_args.args[2]["caption"], "journal\nArtwork: Cover Art Archive")
        self.assertEqual(send.call_count, 1)

    @patch("journal.telegram_call")
    def test_image_rejected_text_fallback(self, send):
        send.side_effect = [ServiceError("bad photo", status=400), {"message_id": 2}]
        self.assertEqual(publish_journal("bot", "channel", "journal", ART), [2])
        self.assertEqual([c.args[1] for c in send.call_args_list], ["sendPhoto", "sendMessage"])

    @patch("journal.telegram_call")
    def test_no_duplicate_send_after_ambiguous_photo_timeout(self, send):
        send.side_effect = ServiceError("timeout")
        with self.assertRaises(ServiceError):
            publish_journal("bot", "channel", "journal", ART)
        self.assertEqual(send.call_count, 1)

    @patch("journal.telegram_call")
    def test_long_caption_keeps_full_report(self, send):
        send.side_effect = [{"message_id": 1}, {"message_id": 2}]
        full = "x" * 1025
        self.assertEqual(publish_journal("bot", "channel", full, ART, "winner"), [1, 2])
        self.assertEqual(send.call_args_list[0].args[2]["caption"], "winner")
        self.assertEqual(send.call_args_list[1].args[2]["text"], full)

if __name__ == "__main__":
    unittest.main()

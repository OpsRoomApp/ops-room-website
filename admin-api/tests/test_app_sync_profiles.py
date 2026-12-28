"""Pure tests for the career rank payload builder (7 ranks, airline, progress).

The builder is the contract between the website sync and the bot:
  * all 7 rank ids (cadet, second_officer, first_officer, senior_first_officer,
    captain, training_captain, check_captain), airline name, airline code and
    the rank progress value;
  * the HIGHEST rank across ALL career profiles, with the airline where it was
    earned; a new Cadet profile never lowers or repeats the public rank;
  * equal or lower ranks are skipped; no airline or no known rank = no payload;
  * progress comes from the payload when present, else mirrors the app gates.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="sync-profiles-boot-"))
os.environ.setdefault("LICENCE_DB_PATH", str(_BOOT_DIR / "licences.sqlite3"))
os.environ.setdefault("ADMIN_API_TOKEN", "admin-test-token-052")
os.environ.setdefault("LICENCE_DEVICE_PROOF", "off")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app_sync  # noqa: E402

DISCORD_ID = 4242
SEVEN = [
    "cadet", "second_officer", "first_officer", "senior_first_officer",
    "captain", "training_captain", "check_captain",
]


def career(rank_id, *, airline="Lufthansa", code="DLH", hours=0.0, sectors=0, landings=0,
           quality=0.0, seniority=0.0, pace="standard", **profile_extra):
    profile = {"rank_id": rank_id, "airline": airline, "airline_code": code, "seniority": seniority}
    profile.update(profile_extra)
    return {
        "profile": profile,
        "totals": {"block_hours": hours, "sectors": sectors, "landings": landings, "landing_quality": quality},
        "progression_pace": pace,
    }


class RankLadderConstantsTests(unittest.TestCase):
    def test_seven_rank_ids_and_names(self):
        self.assertEqual(list(app_sync.CAREER_RANKS), SEVEN)
        self.assertEqual(
            [app_sync.CAREER_RANK_NAMES[r] for r in SEVEN],
            ["Cadet", "Second Officer", "First Officer", "Senior First Officer",
             "Captain", "Training Captain", "Check Captain"],
        )

    def test_aliases_and_contract_airlines(self):
        self.assertEqual(app_sync._norm_rank("senior_captain"), "captain")
        self.assertEqual(app_sync._norm_rank("fleet_captain"), "check_captain")
        self.assertEqual(app_sync._norm_rank("Cadet First Officer"), "cadet")
        self.assertEqual(app_sync._norm_rank("wizard"), "")
        self.assertEqual(app_sync.CAREER_CONTRACTS["short_haul"], ("Continental Short-Haul", "CS"))
        self.assertEqual(app_sync.CAREER_CONTRACTS["global_premium"], ("Global Premium", "GP"))


class ProgressTests(unittest.TestCase):
    def test_computed_progress_mirrors_app_gates(self):
        # second_officer -> first_officer gates (400 h, 200 sectors, 160 landings,
        # 65 quality, 20 seniority): 200/400, 100/200, 85/160, 70/65, 25/30 -> 0.5.
        self.assertEqual(
            app_sync._compute_progress("second_officer", 200, 100, 85, 70, 25, "realistic"), 0.5
        )
        # Pace scales only the hours gate: "standard" x0.5 -> 200/200 = 1.0 for hours;
        # the min is still sectors 100/200 = 0.5.
        self.assertEqual(
            app_sync._compute_progress("second_officer", 200, 100, 85, 70, 25, "standard"), 0.5
        )
        # "relaxed" x0.25 -> 200/100 hours is capped at 1.0; min still 0.5.
        self.assertEqual(
            app_sync._compute_progress("second_officer", 200, 100, 85, 70, 25, "relaxed"), 0.5
        )
        # Quality is the limiting gate here: 30/65.
        self.assertEqual(
            app_sync._compute_progress("second_officer", 200, 100, 85, 30, 25, "realistic"), round(30 / 65, 4)
        )
        # Top rank is complete.
        self.assertEqual(app_sync._compute_progress("check_captain", 1, 1, 1, 1, 1, "realistic"), 1.0)
        # Missing totals: no value is invented.
        self.assertIsNone(app_sync._compute_progress("first_officer", None, None, None, None, None, "standard"))

    def test_payload_progress_wins_over_computed(self):
        data = career("first_officer", hours=0, sectors=0, landings=0, quality=0, seniority=0)
        data["rank_progress"] = {"progress": 0.62, "percent": 62.0}
        entry = app_sync.extract_career_profiles(data, "profile")[0]
        self.assertEqual(entry["progress"], 0.62)
        data2 = career("first_officer")
        data2["profile"]["progress"] = {"percent": 42}
        self.assertEqual(app_sync.extract_career_profiles(data2, "profile")[0]["progress"], 0.42)

    def test_achieved_rank_index_counts(self):
        # A profile that once reached Captain keeps progress from Captain even if
        # the stored rank_id says First Officer (never demotes inside a profile).
        data = career("first_officer", hours=900, sectors=450, landings=350, quality=80, seniority=50,
                      achieved_rank_index=4)
        entry = app_sync.extract_career_profiles(data, "profile")[0]
        self.assertEqual(entry["rank_id"], "first_officer")
        expected = round(min(900 / 3500, 450 / 1800, 350 / 1400, 80 / 82, 50 / 70), 4)
        self.assertEqual(entry["progress"], expected)


class PayloadBuilderTests(unittest.TestCase):
    def test_payload_carries_airline_code_progress_for_all_profiles(self):
        records = [
            ("profile", career("cadet", airline="British Airways", code="BAW")),
            ("profile:lh", career("first_officer", hours=150, sectors=90, landings=70, quality=66, seniority=24)),
        ]
        payload = app_sync.build_career_rank_payload(DISCORD_ID, records)
        self.assertEqual(payload["discord_id"], DISCORD_ID)
        self.assertEqual(payload["to_rank"], "first_officer")
        self.assertEqual(payload["airline"], "Lufthansa")
        self.assertEqual(payload["airline_code"], "DLH")
        self.assertEqual(payload["from_rank"], "")
        self.assertEqual(payload["profiles"], [
            {"rank_id": "cadet", "airline": "British Airways", "airline_code": "BAW", "progress": 0.0},
            {"rank_id": "first_officer", "airline": "Lufthansa", "airline_code": "DLH",
             "progress": payload["progress"]},
        ])
        # Standard pace: next Senior FO gates 600 h, 600 sectors, 500 landings,
        # 72 quality, 30 seniority: 150/600=0.25, 90/600=0.15, 70/500=0.14 -> 0.14.
        self.assertEqual(payload["progress"], 0.14)

    def test_highest_rank_wins_with_its_own_airline(self):
        records = [
            ("profile", career("cadet", airline="British Airways", code="BAW")),
            ("profile:a", career("second_officer", airline="British Airways", code="BAW", hours=200, sectors=100,
                                 landings=80, quality=60, seniority=12)),
            ("profile:b", career("senior_first_officer", airline="Lufthansa", code="DLH", hours=700, sectors=350,
                                 landings=280, quality=75, seniority=35)),
            ("profile:c", career("first_officer", airline="Emirates", code="UAE")),
        ]
        payload = app_sync.build_career_rank_payload(DISCORD_ID, records)
        self.assertEqual(payload["to_rank"], "senior_first_officer")
        self.assertEqual(payload["airline"], "Lufthansa")
        self.assertEqual(payload["airline_code"], "DLH")

    def test_profiles_list_and_profile_list_in_one_payload(self):
        # Career status / ProfilesView payloads carry a ProfileSummaries list.
        listed = {
            "profiles": [
                {"id": "main", "airline": "British Airways", "airline_code": "BAW", "rank_id": "cadet",
                 "progress": {"progress": 0.9}, "hours": 10, "sectors": 4, "landings": 4,
                 "landing_quality": 100, "seniority": 4},
                {"id": "lh", "airline": "Lufthansa", "airline_code": "DLH", "rank_id": "senior_first_officer",
                 "progress": {"percent": 42.0}, "hours": 700, "sectors": 350, "landings": 280,
                 "landing_quality": 75, "seniority": 35},
            ]
        }
        payload = app_sync.build_career_rank_payload(DISCORD_ID, [("profile", listed)])
        self.assertEqual(payload["to_rank"], "senior_first_officer")
        self.assertEqual(payload["airline"], "Lufthansa")
        self.assertEqual(payload["progress"], 0.42)
        self.assertEqual(len(payload["profiles"]), 2)

        nested = {"profile_list": {"profiles": listed["profiles"]}}
        payload2 = app_sync.build_career_rank_payload(DISCORD_ID, [("profile", nested)])
        self.assertEqual(payload2["to_rank"], "senior_first_officer")
        self.assertEqual(payload2["airline"], "Lufthansa")
        self.assertEqual(payload2["progress"], 0.42)

    def test_tie_on_rank_goes_to_higher_progress(self):
        records = [
            ("profile:x", career("first_officer", airline="Qantas", code="QFA", hours=150, sectors=90, landings=70,
                                 quality=66, seniority=24)),
            ("profile:y", {**career("first_officer", airline="Emirates", code="UAE"), "rank_progress": {"progress": 0.8}}),
        ]
        payload = app_sync.build_career_rank_payload(DISCORD_ID, records)
        self.assertEqual(payload["airline"], "Emirates")
        self.assertEqual(payload["airline_code"], "UAE")
        self.assertEqual(payload["progress"], 0.8)

    def test_new_cadet_profile_never_lowers_the_public_rank(self):
        records = [
            ("profile", career("first_officer", hours=150, sectors=90, landings=70, quality=66, seniority=24)),
            ("profile:ba", career("cadet", airline="British Airways", code="BAW")),
        ]
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, records, "first_officer"))
        # Only the new Cadet profile stored (the First Officer profile is gone): still skipped.
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, records[1:], "first_officer"))
        # Equal rank is skipped as well.
        self.assertIsNone(app_sync.build_career_rank_payload(
            DISCORD_ID, [records[0]], "first_officer"))
        # A lower rank than the stored public rank is skipped.
        self.assertIsNone(app_sync.build_career_rank_payload(
            DISCORD_ID, [career("second_officer", hours=300)], "captain"))

    def test_brand_new_cadet_is_not_a_promotion(self):
        self.assertIsNone(app_sync.build_career_rank_payload(
            DISCORD_ID, [("profile", career("cadet"))]))
        # An already earned rank on the first push (no stored public rank) posts.
        payload = app_sync.build_career_rank_payload(
            DISCORD_ID, [("profile", career("second_officer", hours=200, sectors=100, landings=80, quality=60,
                                            seniority=12))])
        self.assertEqual(payload["to_rank"], "second_officer")
        self.assertEqual(payload["from_rank"], "")

    def test_every_rank_id_can_be_posted(self):
        for rank_id in SEVEN[1:]:
            payload = app_sync.build_career_rank_payload(DISCORD_ID, [("profile", career(rank_id))])
            self.assertEqual(payload["to_rank"], rank_id, rank_id)
            self.assertRegex(payload["airline"], r"^\S")
            self.assertEqual(payload["airline_code"], "DLH")

    def test_legacy_contract_rank_maps_to_ladder_and_contract_airline(self):
        legacy = {"profile": {"contract_rank": "first_officer", "contract_id": "flag_wide_body"}}
        payload = app_sync.build_career_rank_payload(DISCORD_ID, [("profile", legacy)])
        self.assertEqual(payload["to_rank"], "first_officer")
        self.assertEqual(payload["airline"], "Flag Carrier")
        self.assertEqual(payload["airline_code"], "FC")
        self.assertNotIn("progress", payload)
        self.assertEqual(payload["profiles"], [
            {"rank_id": "first_officer", "airline": "Flag Carrier", "airline_code": "FC"},
        ])

    def test_no_airline_or_no_rank_queues_nothing(self):
        no_airline = {"profile": {"rank_id": "first_officer", "airline": "", "contract_id": "unknown_contract",
                                  "seniority": 0}, "totals": {"block_hours": 0}}
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, [("profile", no_airline)]))
        unknown_rank = {"profile": {"rank_id": "sky_god", "airline": "Lufthansa"}, "totals": {}}
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, [("profile", unknown_rank)]))
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, []))
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, [("profile", {"profile": {}})]))
        # A higher rank without an airline must not be replaced by a lower one with one.
        records = [
            ("profile:a", career("captain", airline="Lufthansa", code="DLH")),
            ("profile:b", no_airline),
        ]
        # The highest rank (captain) has an airline here, so it is used.
        self.assertEqual(app_sync.build_career_rank_payload(DISCORD_ID, records)["to_rank"], "captain")
        records = [
            ("profile:a", career("first_officer", airline="Lufthansa", code="DLH")),
            ("profile:b", {"profile": {"rank_id": "captain", "airline": "", "contract_id": "unknown_contract"}}),
        ]
        self.assertIsNone(app_sync.build_career_rank_payload(DISCORD_ID, records))

    def test_bad_stored_payload_never_raises(self):
        payload = app_sync.build_career_rank_payload(
            DISCORD_ID,
            [("profile", "not a dict"), ("profile:x", [1, 2, 3]), ("profile:y", career("cadet"))],
        )
        self.assertIsNone(payload)

    def test_highest_profile_helper(self):
        best = app_sync.highest_career_profile([
            ("profile", career("cadet", airline="British Airways", code="BAW")),
            ("profile:lh", career("first_officer")),
        ])
        self.assertEqual(best["rank_id"], "first_officer")
        self.assertEqual(best["airline"], "Lufthansa")


if __name__ == "__main__":
    unittest.main()

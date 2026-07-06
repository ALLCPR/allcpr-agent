"""SOP image matching: the top image must illustrate the detected sub-issue and
every surfaced image must carry curated captions (title + what it shows + when
to use it), so the user is never shown a bare, unexplained thumbnail.
"""
from __future__ import annotations

from app.agents.autocpr_site_manager import answer_question
from app.agents.autocpr_site_manager import sop_answer_engine as engine
from app.agents.autocpr_site_manager.sop_media_index import (
    _SUBISSUE_MEDIA_PRIORITY,
    build_media_index,
)


def test_priority_map_ids_exist_in_index():
    index_ids = {item.id for item in build_media_index()}
    for subissue, ids in _SUBISSUE_MEDIA_PRIORITY.items():
        for media_id in ids:
            assert media_id in index_ids, (subissue, media_id)


# (query, expected top image id) — the top card must show the user's actual
# problem, not a fixed per-scenario order.
_TOP_IMAGE_CASES = {
    "ipad no battery": "tablet_home_two_modules",
    "平板没电": "tablet_home_two_modules",
    "bluetooth won't connect": "app_bls_session_example",
    "app black screen": "app_login_screen",
    "timer reset": "app_login_screen",
    "completion photo": "app_bls_session_example",
    "camera permission denied": "app_bls_session_example",
    "training no data": "app_bls_session_example",
    "what should be on the table": "equipment_placement_diagram",
    "桌上应该有什么": "equipment_placement_diagram",
}


def test_top_image_matches_detected_subissue():
    for q, expected in _TOP_IMAGE_CASES.items():
        a = answer_question(q)
        assert a.sop_images, q
        assert a.sop_images[0].id == expected, (q, a.sop_images[0].id)


def test_every_surfaced_image_has_captions_and_steps():
    # Wherever an image is shown, the user must also get step-by-step guidance
    # and enough caption text to know what the photo is about.
    for q in _TOP_IMAGE_CASES:
        a = answer_question(q)
        assert a.steps, q
        for img in a.sop_images:
            assert img.title, (q, img.id)
            assert img.what_it_shows, (q, img.id)
            assert img.when_to_show, (q, img.id)
            assert img.caution, (q, img.id)


def test_kb_engine_image_refs_carry_captions():
    m = engine.compose_sop_match("the tablet screen is totally dark and nothing happens")
    assert m["found"]
    assert m["image_references"], "expected at least one image reference"
    for ref in m["image_references"]:
        assert ref["title"]
        assert ref["what_it_shows"]
        assert ref["caution"]

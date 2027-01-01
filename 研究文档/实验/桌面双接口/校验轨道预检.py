"""用第 22 批双人物原卡对照 stdio MCP 和桌面内置工具的预检回执。"""
import json
import os
from unittest.mock import patch

from 执行联合卡 import ask_fixture, base
from 校验双接口 import digest, session


def verify(card, other):
    before = digest(card)
    log = card.with_name("observations.jsonl")
    summary = json.loads(card.with_name("summary.json").read_bytes())
    assert summary["sha256"] == digest(log) and before == summary["card"]["sha256"]
    record = dict(successes=0, rejections=0)
    with patch.dict(os.environ, KKAI_ROLLBACK_LOG=str(log)):
        with session(card, record) as call:
            people = call("kkai_objects", kind=0)["objects"]
            tracks = call("kkai_tracks")["tracks"]
            assert len(people) == len(tracks) == 2
            existing = {t["treeIndex"]: t["track"] for t in tracks}
            left = [dict(dictKey=p["dictKey"], guideObjectPath="cf_t_hand_L(work)") for p in people]
            right = [dict(row, guideObjectPath="cf_t_hand_R(work)") for row in left]
            free = call("kkai_preflight", targets=right)
            assert free["canAddAll"] and all(c["existingTracks"] == [] for c in free["checks"])
            assert "recordedRollback" not in free
            request = dict(targets=[right[0], *left], includeRollback=True)
            blocked = call("kkai_preflight", **request)
            first, *checks = blocked["checks"]
            assert not blocked["canAddAll"] and first["existingTracks"] == []
            for person, check in zip(people, checks, strict=True):
                assert check["dictKey"] == person["dictKey"]
                assert check["existingTracks"] == [existing[person["treeIndex"]]]
            history = blocked["recordedRollback"]
            assert history["session"] == summary["session"] and history["cardSHA256"] == before
            assert history["rolledBack"] == sum(v["rolled_back"] for v in summary["runs"].values()) == 4
            assert history["pausedSamples"] == sum(v["paused_samples"] for v in summary["runs"].values()) == 30
            unknown = call("kkai_preflight", targets=[dict(left[0], guideObjectPath="cf_t_hand_L")])
            assert not unknown["canAddAll"] and unknown["checks"][0]["blocked"]
            for targets in ([], left * 2, [dict(left[0], dictKey=-1)], [dict(left[0], guideObjectPath="")]):
                call("kkai_preflight", reject=True, targets=targets)
            assert call("kkai_tracks")["tracks"] == tracks

        def steps(replies):
            if not replies:
                return "kkai_preflight", request
            assert json.loads(replies[0]) == blocked

        reply = ask_fixture(card, "预检两人腕轨并查看本卡历史回退记录", steps, studio=False)
        assert reply["calls"] == ["kkai_preflight"] and reply["preflights"] == [blocked]
        assert not reply.get("executions") and not reply.get("drafts")
        # The second actor's key differs between male and female cards.
        # Target actor zero so a missing actor cannot mask a card mismatch.
        common = next(item for item in left if item["dictKey"] == 0)
        assert digest(other) != before
        with session(other, record) as call:
            call("kkai_preflight", reject=True, targets=[common], includeRollback=True)
    assert before == digest(card)
    return dict(card=card.relative_to(base).as_posix(), result=blocked, embeddedCalls=reply["calls"],
                sameEmbeddedResult=True, sourceUnchanged=True, **record)


def verify_all():
    cards = sorted((base / "22 单侧隔离与双人物回退/双人物回退").glob("*/*/腕轨冲突/已有腕轨.png"))
    assert len(cards) == 8
    return [verify(card, cards[i - 1]) for i, card in enumerate(cards)]


if __name__ == "__main__":
    assert __debug__
    print(json.dumps(verify_all(), ensure_ascii=False, indent=2))

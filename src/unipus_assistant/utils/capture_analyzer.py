from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional


@dataclass(frozen=True)
class CaptureItem:
    path: Path
    url: str
    method: str
    resource_type: str
    post_data: Optional[str]
    body: Any


@dataclass(frozen=True)
class ScoredCapture:
    score: int
    reason: str
    item: CaptureItem


_KEYWORDS: list[tuple[str, int]] = [
    ("review", 10),
    ("report", 10),
    ("analysis", 8),
    ("explain", 8),
    ("solution", 8),
    ("answer", 6),
    ("correct", 6),
    ("standard", 6),
    ("result", 4),
    ("detail", 4),
    ("submit", 2),
]


def iter_capture_files(captures_dir: Path) -> Iterable[Path]:
    if not captures_dir.exists():
        return []
    return sorted(captures_dir.glob("*.json"), key=lambda p: p.stat().st_mtime)


def _load_capture(path: Path) -> Optional[CaptureItem]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

    meta = obj.get("meta") or {}
    req = meta.get("request") or {}

    url = str(meta.get("url") or "")
    method = str(req.get("method") or "")
    resource_type = str(req.get("resource_type") or "")
    post_data = req.get("post_data")
    if post_data is not None:
        post_data = str(post_data)

    body = obj.get("body")

    if not url:
        return None

    return CaptureItem(
        path=path,
        url=url,
        method=method,
        resource_type=resource_type,
        post_data=post_data,
        body=body,
    )


def load_captures(captures_dir: Path, limit: Optional[int] = None) -> list[CaptureItem]:
    items: list[CaptureItem] = []
    for p in iter_capture_files(captures_dir):
        item = _load_capture(p)
        if item is None:
            continue
        items.append(item)
        if limit is not None and len(items) >= limit:
            break
    return items


def _is_unipus_blob(v: Any) -> bool:
    return isinstance(v, str) and v.startswith("unipus.")


def extract_instance_ids_from_submit_post(post_data: str) -> list[str]:
    try:
        payload = json.loads(post_data)
    except Exception:
        return []

    ids: list[str] = []
    for qd in payload.get("quesDatas") or []:
        if isinstance(qd, dict) and qd.get("instanceId"):
            ids.append(str(qd["instanceId"]))
    return ids


def classify_url(url: str) -> str:
    u = url.lower()
    if "/course/api/v3/newexploration/submit" in u:
        return "submit"
    if "/api/mobile/user_module/" in u:
        return "user_module"
    if "/course/api/v3/content/" in u:
        return "content"
    if "sso" in u:
        return "sso"
    if "datasink" in u or "buried" in u:
        return "telemetry"
    return "other"


def score_capture(item: CaptureItem) -> ScoredCapture:
    url_l = item.url.lower()

    score = 0
    reasons: list[str] = []

    ctype = classify_url(item.url)
    if ctype == "submit":
        score += 6
        reasons.append("submit")
    elif ctype == "user_module":
        score += 5
        reasons.append("user_module")
    elif ctype == "content":
        score += 4
        reasons.append("content")

    for kw, w in _KEYWORDS:
        if kw in url_l:
            score += w
            reasons.append(kw)

    if item.post_data:
        score += 1
        reasons.append("post")

    body = item.body
    if isinstance(body, dict):
        if _is_unipus_blob(body.get("analysis")):
            score += 3
            reasons.append("analysis_blob")
        if _is_unipus_blob(body.get("content")):
            score += 3
            reasons.append("content_blob")

        # Surface judgement summary payloads for easier triage
        if ctype == "user_module":
            data = body.get("data")
            if isinstance(data, dict):
                state = data.get("state")
                if isinstance(state, dict):
                    ext = state.get("__EXTEND_DATA__")
                    if isinstance(ext, dict) and "__SUMMARY__" in ext:
                        score += 4
                        reasons.append("summary")
                        summ = ext.get("__SUMMARY__")
                        if isinstance(summ, dict) and "answerList" in summ:
                            score += 2
                            reasons.append("answerList")

    if item.post_data and "instanceId" in item.post_data:
        score += 2
        reasons.append("instanceId")

    reason = ",".join(reasons) if reasons else ""
    return ScoredCapture(score=score, reason=reason, item=item)


def summarize_submit(item: CaptureItem) -> dict[str, Any]:
    if not item.post_data:
        return {}
    try:
        payload = json.loads(item.post_data)
    except Exception:
        return {}

    third_party = payload.get("thirdPartyJudges")
    reply_types: list[str] = []
    question_types: list[str] = []
    if isinstance(third_party, str) and third_party:
        try:
            judges = json.loads(third_party)
            if isinstance(judges, list):
                for j in judges:
                    if isinstance(j, dict):
                        rt = j.get("reply_type")
                        qt = j.get("question_type")
                        if rt:
                            reply_types.append(str(rt))
                        if qt:
                            question_types.append(str(qt))
        except Exception:
            pass

    instance_ids = extract_instance_ids_from_submit_post(item.post_data)

    return {
        "groupId": payload.get("groupId"),
        "courseId": payload.get("courseId"),
        "openId": payload.get("openId"),
        "instanceIds": instance_ids,
        "replyTypes": sorted(set(reply_types)),
        "questionTypes": sorted(set(question_types)),
    }


def summarize_user_module(item: CaptureItem) -> dict[str, Any]:
    body = item.body
    if not isinstance(body, dict):
        return {}

    data = body.get("data")
    if not isinstance(data, dict):
        return {}

    state = data.get("state")
    if not isinstance(state, dict):
        return {}

    ext = state.get("__EXTEND_DATA__")
    if not isinstance(ext, dict):
        return {}

    summary = ext.get("__SUMMARY__")
    if not isinstance(summary, dict):
        return {}

    answer_list = summary.get("answerList")
    if not isinstance(answer_list, dict):
        return {}

    rules: list[str] = []
    qtypes: list[str] = []
    reply_types: list[str] = []

    for _, v in answer_list.items():
        if not isinstance(v, dict):
            continue
        if v.get("rule"):
            rules.append(str(v.get("rule")))
        if v.get("question_type"):
            qtypes.append(str(v.get("question_type")))
        student = v.get("student_answer")
        if isinstance(student, dict) and student.get("reply_type"):
            reply_types.append(str(student.get("reply_type")))

    ques_data = state.get("quesData")
    instance_ids: list[str] = []
    if isinstance(ques_data, str) and ques_data:
        try:
            qds = json.loads(ques_data)
            if isinstance(qds, list):
                for qd in qds:
                    if isinstance(qd, dict) and qd.get("instanceId"):
                        instance_ids.append(str(qd.get("instanceId")))
        except Exception:
            pass

    return {
        "module": data.get("module"),
        "course": data.get("course"),
        "rules": sorted(set(rules)),
        "questionTypes": sorted(set(qtypes)),
        "replyTypes": sorted(set(reply_types)),
        "instanceIds": instance_ids,
    }


def summarize_content(item: CaptureItem) -> dict[str, Any]:
    body = item.body
    if not isinstance(body, dict):
        return {}

    return {
        "code": body.get("code"),
        "schema": body.get("schema"),
        "k": body.get("k"),
        "has_blob": _is_unipus_blob(body.get("content")),
    }


def extract_group_from_user_module_url(url: str) -> Optional[str]:
    m = re.search(r"/api/mobile/user_module/[^/]+/([^/?]+)", url)
    if not m:
        return None
    module = m.group(1)
    if "-" in module:
        return module.split("-", 1)[0]
    return module

"""Lay ID "Build dang chay" tu phan dieu tra (findings) de dien cot "Thuc te trong app" cho dong lech.

Log khong in ID cua vi tri in-app va APK chi chua chuoi ID tran (khong kem ten vi tri), nen cap
"sheet ghi -> build dang chay" chi co o phan dieu tra cua tung luot. Doc hai dang ma findings dung:
  - bang: <td><code>ten</code></td><td>sheet</td><td>…high / …thuong</td>  -> ten_high, ten
  - khoi so sanh: <h2> liet ke <code>ten</code> theo thu tu + "Build dang chay" cac .tail cung thu tu
Duoi ID ("…6732647736") noi lai thanh ID day du theo danh sach ID trong APK (build_ad_ids).
"""
import re

_TR = re.compile(r"<tr>\s*<td><code>([\w.]+)</code></td>\s*<td>.*?</td>\s*<td>(.*?)</td>\s*</tr>", re.S)
_TAIL = re.compile(r"(\d{6,})")
_H2 = re.compile(r"<h2>(.*?)</h2>(.*?)(?=<h2>|\Z)", re.S)
_CODE = re.compile(r"<code>([\w.]+)</code>")
_SIDE_BUILD = re.compile(r'class="side side--build">(.*?)</div>\s*</div>', re.S)
_SPAN_TAIL = re.compile(r'class="tail">(\d+)<')
HIGH = "_high"


def _full(tail: str, ids_trong_apk: list[str]) -> str:
    return next((i for i in ids_trong_apk if i.endswith("/" + tail)), f"…{tail}")


def actual_ids(findings_html: str, ids_trong_apk: list[str]) -> dict[str, str]:
    """{ten vi tri (dung nhu label dong sheet) -> ID ban build dang chay}."""
    ra: dict[str, str] = {}
    for ten, cot_ban_chay in _TR.findall(findings_html or ""):
        duoi = _TAIL.findall(re.sub(r"<[^>]+>", " ", cot_ban_chay))
        if len(duoi) == 2:
            goc = ten[: -len(HIGH)] if ten.endswith(HIGH) else ten
            ra[goc + HIGH], ra[goc] = _full(duoi[0], ids_trong_apk), _full(duoi[1], ids_trong_apk)
    for tieu_de, than in _H2.findall(findings_html or ""):
        ten = _CODE.findall(tieu_de)
        ben = _SIDE_BUILD.search(than)
        duoi = _SPAN_TAIL.findall(ben.group(1)) if ben else []
        if ten and len(ten) == len(duoi):
            for t, d in zip(ten, duoi):
                ra.setdefault(t, _full(d, ids_trong_apk))
    return ra


def dien_dong_lech(sections: dict, findings_html: str, ids_trong_apk: list[str]) -> None:
    """Dong lech chua co ID thuc te -> lay tu phan dieu tra (nguon 'findings')."""
    ids = actual_ids(findings_html, ids_trong_apk)
    if not ids:
        return
    for rows in sections.values():
        for row in rows:
            # Dong cap normal co the de trong label -> so ca label lan ten vi tri o `value`.
            ten = next((t for t in (row.get("label"), row.get("value")) if t in ids), None)
            if not row["found"] and not row.get("actual") and ten:
                row["actual"], row["actual_src"] = ids[ten], "findings"

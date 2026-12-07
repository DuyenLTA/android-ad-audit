"""Render a snapshot into the shareable artifact page for the ads team.

`report_renderer.py` writes the operator's page -- the one a local run
links to right after a run. This one targets a different reader: the page that
gets published and sent to whoever owns the checklist, so it leads with the
score (how many rows khớp, how many lệch) and only then opens the tables.

What the fan-out proves about the rows the mechanical pass could not settle
differs every run, so that part is not generated: it is written per run and
passed in as an HTML fragment. Everything derived from the snapshot -- score,
section chips, row tables, leftover IDs -- is generated here.
"""
import argparse
import html
import json
import shutil
from datetime import datetime
from pathlib import Path

from apk_verifier import is_sample_ad_id
from artifact_run_context import capture_warning, delta_note, mode_label
from check_ads import ID_RE, checklist_values
from console_encoding import use_utf8_console
from findings_actual_ids import dien_dong_lech

HERE = Path(__file__).parent
TEMPLATE = HERE / "artifact_report_template.html"


def _label_for(package: str, registry_apps: list[dict] | None) -> str:
    """The app's display name from the registry, falling back to its package."""
    for app in registry_apps or []:
        if app.get("package") == package:
            return app.get("label") or package
    return package


def _row_html(row: dict) -> str:
    """One checklist row. A row with no label is the normal half of a double-id pair."""
    failed = not row["found"]
    label = (
        html.escape(row["label"])
        if row["label"]
        else '<span class="twin">↳ cặp normal</span>'
    )
    # Section 3 keeps the placement name in `value` and the real ad unit ID in alt_values.
    alt = (
        f'<span class="altid">{html.escape(row["alt_values"][0])}</span>'
        if row.get("alt_values")
        else ""
    )
    # Chi thay trong APK (log chua thay app load) -> khop chua chac: tach mau rieng de khong lan voi khop that.
    apk_only = not failed and row.get("actual_src") == "apk"
    status = (
        '<span class="st st--miss">Lệch</span>'
        if failed
        else '<span class="st st--apk">Khớp (APK)</span>'
        if apk_only
        else '<span class="st st--ok">Khớp</span>'
    )
    note = f'<div class="rownote">{html.escape(row["note"])}</div>' if row.get("note") else ""
    return (
        f'<tr class="{"tr--miss" if failed else ""}">'
        f'<td class="c-label">{label}</td>'
        f'<td class="c-val"><span class="val">{html.escape(row["value"])}</span>{alt}</td>'
        f'<td class="c-val">{_actual_html(row)}</td>'
        f'<td class="c-st">{status}{note}</td></tr>'
    )


ACTUAL_SRC = {
    "log": "app in ra log lúc chạy",
    "apk": "chỉ thấy trong APK, log chưa thấy app load",
    "findings": "bản đang chạy (theo phần điều tra)",
}


def _actual_html(row: dict) -> str:
    """ID / giá trị thật trong app cho dòng này, kèm nguồn bằng chứng (log hay APK)."""
    actual = row.get("actual")
    if not actual:
        return '<span class="altid">— không thấy trong log / APK</span>'
    src = ACTUAL_SRC.get(row.get("actual_src") or "", "")
    return (
        f'<span class="val">{html.escape(actual)}</span>'
        + (f'<span class="altid">{html.escape(src)}</span>' if src else "")
    )


def _section_html(index: int, name: str, rows: list[dict]) -> str:
    matched = sum(1 for r in rows if r["found"])
    frac_class = "frac--ok" if matched == len(rows) else "frac--miss"
    body = "".join(_row_html(r) for r in rows)
    # Chỉ mở sẵn section còn dòng lệch. Section khớp hết là dữ liệu tra cứu --
    # mở hết ra thì phần điều tra bị đẩy xuống dưới hàng chục dòng đều Khớp.
    opened = " open" if matched < len(rows) else ""
    return (
        f'<details class="sec" id="sec{index}"{opened}>'
        f'<summary><span class="sec-name">{html.escape(name)}</span>'
        f'<span class="sec-frac {frac_class}">{matched}/{len(rows)} khớp</span></summary>'
        f'<div class="tbl-scroll"><table>'
        f"<thead><tr><th>Label</th><th>Giá trị (sheet)</th><th>Thực tế trong app</th><th>Kết quả</th></tr></thead>"
        f"<tbody>{body}</tbody></table></div></details>"
    )


def _chip_html(index: int, name: str, rows: list[dict]) -> str:
    matched = sum(1 for r in rows if r["found"])
    chip_class = "chip--ok" if matched == len(rows) else "chip--miss"
    return (
        f'<a class="statchip {chip_class}" href="#sec{index}">'
        f'<span class="statchip-name">{html.escape(name)}</span>'
        f'<span class="statchip-frac">{matched}/{len(rows)}</span></a>'
    )


def leftover_ids(snapshot: dict, triage: dict | None) -> list[str]:
    """Ad IDs the build carries that no checklist row claims.

    The snapshot's own `leftover_ids` only holds IDs seen in the capture log, so a
    run whose log missed the ad screens reported none even when the APK held a
    dozen unlisted production IDs. The APK scan (`build_ad_ids` in the triage) is
    folded in too -- minus SDK sample/placeholder IDs, and only when the triage is
    for the same build as the snapshot.
    """
    ids = set(snapshot["result"].get("leftover_ids", []))
    same_build = triage and str(triage.get("version_code")) == str(snapshot.get("version_code"))
    if same_build and triage.get("build_ad_ids"):
        rows = [r for rs in snapshot["result"]["sections"].values() for r in rs]
        claimed = checklist_values(rows)
        ids.update(
            v for v in triage["build_ad_ids"]
            if ID_RE.fullmatch(v) and not is_sample_ad_id(v) and v not in claimed
        )
    return sorted(ids)


def _leftover_html(ids: list[str], highlight: tuple[str, ...]) -> str:
    """IDs the build uses that no checklist row claims.

    An ID the findings section already explains gets pointed back at it; the
    rest are left unlabelled rather than guessed at.
    """
    items = []
    for ad_id in ids:
        tag = (
            ' <span class="tag">có trong phần điều tra</span>'
            if any(ad_id.endswith(h) for h in highlight)
            else ""
        )
        items.append(f"<li><code>{html.escape(ad_id)}</code>{tag}</li>")
    return "".join(items) or "<li>Không có.</li>"


def render(
    snapshot: dict,
    *,
    app_label: str,
    findings_html: str = "",
    notes_html: str = "",
    highlight: tuple[str, ...] = (),
    triage: dict | None = None,
    run: str = "",
    mode: str = "",
    report: str = "",
    template_path: Path = TEMPLATE,
) -> str:
    sections = snapshot["result"]["sections"]
    # Dong lech: ID ban dang chay chi co o phan dieu tra -> dien vao cot "Thuc te trong app".
    if triage and str(triage.get("version_code")) == str(snapshot.get("version_code")):
        dien_dong_lech(sections, findings_html, triage.get("build_ad_ids") or [])
    leftover = leftover_ids(snapshot, triage)
    total = sum(len(rows) for rows in sections.values())
    matched = sum(1 for rows in sections.values() for r in rows if r["found"])

    chips, tables = [], []
    for i, (name, rows) in enumerate(sections.items(), start=1):
        chips.append(_chip_html(i, name, rows))
        tables.append(_section_html(i, name, rows))

    fields = {
        "TITLE": html.escape(app_label),
        "PKG": html.escape(snapshot["package"]),
        "VC": html.escape(str(snapshot.get("version_code", "?"))),
        "AUDITED_AT": html.escape(snapshot.get("audited_at", "")),
        "TOTAL": str(total),
        "MATCHED": str(matched),
        "MISSED": str(total - matched),
        "LEFTOVER_N": str(len(leftover)),
        # Thanh tỉ lệ khớp/lệch trên đầu trang. Một dòng lệch giữa 72 dòng nhìn
        # ra ngay là một vạch mỏng, thay vì phải tự chia hai con số.
        "MATCH_PCT": f"{(matched / total * 100) if total else 0:.4g}",
        "CHIPS": "".join(chips),
        "TABLES": "".join(tables),
        "LEFTOVER": _leftover_html(leftover, highlight),
        "FINDINGS": findings_html,
        "NOTES": notes_html,
        # Bối cảnh của đúng lượt này -- trước đây gõ tay vào template, nên một
        # trang từng khai "delta: không đổi" cạnh run id của lượt khác.
        "RUN": html.escape(run) if run else "không rõ run",
        "MODE": html.escape(mode_label(mode)),
        "DELTA": html.escape(delta_note(triage)),
        "REPORT": html.escape(report),
        "CAPTURE_WARNING": capture_warning(triage),
    }
    page = template_path.read_text(encoding="utf-8")
    for key, value in fields.items():
        page = page.replace("{{" + key + "}}", value)
    return page


def archive_previous(out: Path) -> Path | None:
    """Keep the page this run is about to replace, named by when it was built.

    The artifact is republished to one URL on purpose -- the link is shared, and
    a new link would quietly turn the shared one into an old version. The cost is
    that the previous page stops existing anywhere the moment the next run wins,
    so "what did the report say last time" becomes unanswerable beyond the delta.
    A copy is cents of disk and the only record of what the ads team was actually
    shown.
    """
    if not out.exists():
        return None
    stamp = datetime.fromtimestamp(out.stat().st_mtime).strftime("%y%m%d-%H%M%S")
    kept = out.parent / "history" / f"{out.stem}-{stamp}{out.suffix}"
    kept.parent.mkdir(parents=True, exist_ok=True)
    # Copy, not move: a write that fails after this should still leave the
    # published page on disk where it was.
    shutil.copy2(out, kept)
    return kept


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    parser.add_argument("--snapshots", default=str(HERE / "snapshots"))
    parser.add_argument("--registry", default=str(HERE / "apps.json"))
    parser.add_argument("--findings", help="HTML fragment: this run's fan-out findings")
    parser.add_argument("--notes", help="HTML fragment: việc cần làm (thường một câu cho ads-team)")
    parser.add_argument("--highlight", nargs="*", default=[], help="leftover IDs the findings explain")
    parser.add_argument("--run", default="", help="ID lượt workflow, ví dụ wf_8f6c22cc-5a6")
    parser.add_argument("--mode", default="", choices=["", "capture", "apk", "skip"])
    parser.add_argument("--report", default="", help="đường dẫn báo cáo markdown của lượt này")
    parser.add_argument("--triage", help="mặc định: out/<package>-triage.json")
    parser.add_argument("--out", help="default: out/<package>-artifact.html")
    args = parser.parse_args()

    snapshot = json.loads(
        (Path(args.snapshots) / f"{args.package}.json").read_text(encoding="utf-8")
    )
    registry = Path(args.registry)
    apps = json.loads(registry.read_text(encoding="utf-8")).get("apps") if registry.exists() else None
    findings = Path(args.findings).read_text(encoding="utf-8") if args.findings else ""
    notes = Path(args.notes).read_text(encoding="utf-8") if args.notes else ""

    # Thiếu triage thì trang vẫn dựng được, chỉ là không khai được delta và
    # không cảnh báo được gì về lượt capture.
    triage_path = Path(args.triage or HERE / "out" / f"{args.package}-triage.json")
    triage = (
        json.loads(triage_path.read_text(encoding="utf-8"))
        if triage_path.exists()
        else None
    )

    out = Path(args.out or HERE / "out" / f"{args.package}-artifact.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    archive_previous(out)
    out.write_text(
        render(
            snapshot,
            app_label=_label_for(args.package, apps),
            findings_html=findings,
            notes_html=notes,
            highlight=tuple(args.highlight),
            triage=triage,
            run=args.run,
            mode=args.mode,
            report=args.report,
        ),
        encoding="utf-8",
    )
    print(out)


if __name__ == "__main__":
    use_utf8_console()
    main()

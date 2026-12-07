from findings_actual_ids import actual_ids, dien_dong_lech

FINDINGS = """
<h2>Home — <code>501_home_banner_high</code>, <code>501_home_banner</code></h2>
<div class="duel">
  <div class="side side--sheet"><div class="idblock"><span class="tail">111</span></div></div>
  <div class="side side--build">
    <div class="idblock"><span class="prefix">ca-app-pub-1/</span><span class="tail">6201159107</span></div>
    <div class="idblock"><span class="prefix">ca-app-pub-1/</span><span class="tail">8715641803</span></div>
  </div>
</div>
<h2>Mục 3</h2>
<table><tbody>
<tr><td><code>native_loading</code></td><td><s>…4562011120 / …2170992363</s></td><td>…6732647736 / …6325453627</td></tr>
</tbody></table>
"""
IDS = ["ca-app-pub-1/6732647736", "ca-app-pub-1/6325453627", "ca-app-pub-1/6201159107"]


def test_reads_running_ids_from_table_and_duel_blocks():
    ids = actual_ids(FINDINGS, IDS)
    assert ids["native_loading_high"] == "ca-app-pub-1/6732647736"
    assert ids["native_loading"] == "ca-app-pub-1/6325453627"
    assert ids["501_home_banner_high"] == "ca-app-pub-1/6201159107"
    assert ids["501_home_banner"] == "…8715641803"          # khong co trong danh sach APK -> giu duoi


def test_fills_only_mismatched_rows_without_an_actual_id():
    rows = [
        {"label": "native_loading_high", "value": "x", "found": False},
        {"label": "", "value": "native_loading", "found": False},
        {"label": "501_home_banner", "value": "y", "found": True, "actual": "ca-app-pub-1/1", "actual_src": "log"},
    ]
    dien_dong_lech({"S": rows}, FINDINGS, IDS)
    assert (rows[0]["actual"], rows[0]["actual_src"]) == ("ca-app-pub-1/6732647736", "findings")
    assert rows[1]["actual"] == "ca-app-pub-1/6325453627"
    assert rows[2]["actual"] == "ca-app-pub-1/1"

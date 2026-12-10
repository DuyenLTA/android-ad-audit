---
description: Audit checklist quảng cáo cho một hoặc nhiều app theo package, rồi xuất báo cáo artifact
argument-hint: "<package> [<package> ...] [--skip|--apk] [--force] [--serial <serial>]"
---

Chạy workflow `audit-fanout` rồi xuất báo cáo. Tham số người dùng đưa vào: $ARGUMENTS

## 0. Tìm repo root trước đã

Command này chạy được từ thư mục bất kỳ, nên **đừng giả định CWD**. Tìm repo
theo thứ tự, lấy cái đầu tiên có `tools/ad-checklist-diff/audit_runner.py`:

1. `git rev-parse --show-toplevel` (nếu CWD đang nằm trong chính repo này)
2. biến môi trường `$AD_AUDIT_REPO`
3. `~/android-ad-audit`

Không thấy thì dừng, nói rõ đã tìm ở đâu. Gọi đường dẫn tìm được là `<repo>`.

Gọi `<venv>` = `<repo>/.venv/Scripts` trên Windows, `<repo>/.venv/bin` trên
macOS/Linux. Mọi lệnh Python dưới đây gọi qua `<venv>/python`.

Từ đây trở đi mọi lệnh bash đều mở đầu bằng `cd <repo> && …`, và mọi đường dẫn
truyền cho agent đều là **tuyệt đối**. Agent không thừa hưởng CWD của phiên
gọi — đường dẫn tương đối là cách chắc chắn nhất để nó đọc nhầm file.

## 1. Lấy package

Một lượt nhận **một hoặc nhiều** package, cách nhau bằng khoảng trắng. Mọi chuỗi
trong `$ARGUMENTS` không bắt đầu bằng `--` đều là một package cần phân giải.

Command này **chỉ nhận package id**, không nhận tên app. Khớp theo tên là khớp
mờ: gõ thiếu một ký tự thì nó trả về app hàng xóm chứ không trả về lỗi, và lượt
capture mặc định `pm clear` đúng cái app nó nhận được — sai app là xoá dữ liệu
của app không liên quan. Package id gõ sai thì phải hỏng ra mặt, đừng đoán hộ.

`$ARGUMENTS` không có chuỗi nào trông như package (`com.abc.xyz`) thì **dừng**,
in registry ra và hỏi người dùng chọn. Không nêu app thì cũng **đừng chạy cả
registry thay thế** — lượt chạy chỉ đụng tới những app người dùng chỉ đích danh.

Trước khi dừng, báo Discord (không có webhook thì lệnh tự bỏ qua, đừng dừng vì nó):

```
cd <repo> && <venv>/python tools/ad-checklist-diff/discord_notify.py --kind stop \
  --title "Thiếu package · /audit-fanout" --line "Chưa có package id trong lệnh" \
  --action "Gõ lại /audit-fanout <package>"
```

Có package thì phân giải **từng cái một** — vẫn **đừng tự so chuỗi**:

```
cd <repo> && <venv>/python tools/ad-checklist-diff/find_app.py --exact "<package>"
```

Package **không cần có sẵn trong `apps.json`**. Registry chỉ là cache: mỗi tab
trong sheet tự khai dòng `Package name` của nó, nên tab nào thuộc app nào là đọc
được. Registry biết thì trả lời ngay, không biết thì nó hỏi sheet.

Theo exit code:

- `0` — phân giải được, chạy nó. In kèm `gid=… — từ sheet, chưa có trong
  registry` nghĩa là app chưa được ghi vào `apps.json`; vẫn chạy bình thường
- `1` — **dừng**, in nguyên văn lý do (hai lý do cuối `find_app.py` đã tự báo
  Discord, đừng báo lại). Ba lý do khác nhau, đừng gộp:
  - *Không phải package id* — người dùng gõ tên app. Hỏi lại package
  - *Sheet không có tab nào khai package này* — chưa có checklist để đối chiếu.
    Không có gì để chạy; báo để nhờ ads-team thêm tab
  - *Sheet có 2 tab cùng khai package này* — chọn bừa là đối chiếu nhầm
    checklist. **Hỏi người dùng** tab nào đúng, rồi ghi entry vào `apps.json`
    với `gid` đó

Nhiều package thì "dừng" ở trên nghĩa là **loại package đó khỏi lượt**, không
phải huỷ cả lượt: các package phân giải được vẫn chạy, package bị loại được nêu
lại kèm lý do trong lời báo. Package trùng nhau thì chỉ giữ một. Ca 2 tab cùng
khai package thì hỏi người dùng **trước khi** gọi workflow, gộp mọi câu hỏi vào
một lần hỏi. Sau khi lọc mà không còn package nào thì mới dừng hẳn.

Trừ khi có `--skip`, lọc thêm app chưa cài trên máy — cả `capture` lẫn `apk`
đều lấy APK từ máy:

```
adb shell pm path <package>
```

Không in ra dòng `package:` nào thì loại app đó, lý do "chưa cài trên máy". Lọc
ở đây vì runner gặp app thiếu chỉ in `[lỗi]` rồi đi tiếp, còn workflow thì không
nhận ra lỗi đó và vẫn đưa app cho agent phán trên một triage không tồn tại.

Muốn app khỏi phải tra sheet mỗi lượt thì ghi nó vào registry một lần:

```
cd <repo> && <venv>/python tools/ad-checklist-diff/find_app.py --device --add "<tên trên icon>"
```

Đây là tiện ích, không phải điều kiện để chạy.

## 2. Gọi workflow

Workflow tool **chỉ nhận `scriptPath` nằm trong working directory của phiên**,
mà command này chạy từ đâu cũng được — nên trỏ thẳng vào `<repo>/.claude/...`
sẽ hỏng đúng những lượt chạy ngoài repo. Copy script ra chỗ phiên đọc được
trước đã, **luôn luôn**, đừng chờ nó báo lỗi rồi mới vòng:

```
cp <repo>/.claude/workflows/audit-fanout.mjs <scratchpad>/audit-fanout.mjs
```

`<scratchpad>` là thư mục scratchpad của phiên (system prompt có nêu). Copy
không đổi hành vi gì: `repoDir` và `toolDir` truyền vào là đường dẫn tuyệt đối,
nên script chạy ở đâu cũng đọc đúng repo.

Rồi gọi Workflow tool với `scriptPath: "<scratchpad>/audit-fanout.mjs"` và args:

- `apps`: **tất cả** package phân giải được ở bước 1, trong một lần gọi. Bắt
  buộc, không bao giờ để rỗng. Đừng gọi workflow một lần cho mỗi app: capture
  lái chung một máy, hai lượt chạy cùng lúc là log app này lẫn vào app kia và
  `pm clear` chéo nhau. Trong một lần gọi, runner tự capture lần lượt từng app,
  còn phần agent điều tra thì chạy song song.
- `repoDir`: `<repo>`
- `toolDir`: `<repo>/tools/ad-checklist-diff`
- `python`: `<venv>/python` (đường dẫn tuyệt đối)
- `audit`: `"capture"` mặc định · `"apk"` nếu có cờ `--apk` · `"skip"` nếu có cờ `--skip`
- `force`: `true` nếu có cờ `--force`
- `serial`: giá trị của `--serial` nếu có. Cắm nhiều máy thì **bắt buộc**: thiếu nó
  capture lái máy adb tự chọn, có khi là máy của lượt khác. Lệnh `adb shell pm path`
  ở bước 1 cũng kèm `-s <serial>`

Đừng dùng `name: "audit-fanout"`: tên chỉ phân giải được khi phiên mở đúng tại
repo root. Cũng đừng đọc file rồi truyền vào `script` — script dài vài trăm dòng,
lượt nào cũng nhét nguyên nó vào hội thoại là tốn vô ích.

Mặc định `capture` sẽ lái máy thật và chạy `pm clear` trên app — đó là chế độ
hoạt động bình thường của tool, không phải thao tác nguy hiểm, cứ chạy. Có nói
trong lời báo là đã capture lại, đừng dừng lại hỏi chọn chế độ.

Nhiều app thì phần capture mất vài phút mỗi app. Báo người dùng một câu là
workflow đang chạy bao nhiêu app, rồi chờ thông báo xong, đừng poll.

## 3. Xuất báo cáo artifact

Với mỗi app vừa chạy — mỗi app một trang riêng, một link riêng, kể cả app
`clean` (trang vẫn có thống kê khớp/lệch):

1. Viết mảnh HTML phần điều tra vào `<repo>/tools/ad-checklist-diff/out/<package>-findings.html`
   và phần việc-cần-làm vào `…/out/<package>-notes.html`, dựa trên `confirmed` /
   `disputed` / `unresolved` mà workflow trả về. Không có finding nào thì bỏ qua
   hai file này.

   **Người đọc là ads-team, không phải người viết tool.** Họ cần biết lệch ở đâu:
   dòng nào, sheet ghi gì, build đang chạy gì. Không cần xem lại đường đi của lập
   luận. Cụ thể:

   - Mỗi dòng lệch trình bày bằng khối `.duel` hai cột — `side--sheet` (ID sheet
     ghi, gạch ngang) cạnh `side--build` (ID build đang chạy), mỗi bên một câu
     ngắn nói vì sao. Nhiều ID cùng một kiểu lệch thì dùng một bảng.
   - **KHÔNG** trích số dòng log, PID, tên hàm SDK, hay chuỗi `capture.log:NNNNN`.
     Bằng chứng chi tiết đã nằm trong báo cáo markdown ở bước 4 — trang artifact
     không phải chỗ chép lại nó.
   - **KHÔNG** viết mục "phản-giả thuyết đã loại", "câu hỏi chưa giải quyết", hay
     kể lại việc agent đã kiểm những gì. Đó là chuyện nội bộ của lượt chạy.
   - `notes.html` chỉ gồm việc cần làm — thường đúng một câu "cần ads-team xác
     nhận X". Thêm tối đa một câu nữa nếu lượt chạy có cảnh báo thật sự đổi cách
     đọc kết quả (ví dụ tool chỉ đối chiếu chiều sheet → build, nên khớp hết
     không có nghĩa là không còn ID ngoài checklist).
2. Dựng trang:

   ```
   cd <repo> && <venv>/python tools/ad-checklist-diff/artifact_report_builder.py <package> \
     --findings tools/ad-checklist-diff/out/<package>-findings.html \
     --notes    tools/ad-checklist-diff/out/<package>-notes.html \
     --highlight <đuôi ID mà phần điều tra có giải thích> \
     --run <run ID workflow vừa trả về> \
     --mode <capture|apk|skip — đúng chế độ vừa chạy> \
     --report plans/reports/<báo cáo bước 4>.md
   ```

   `--run`, `--mode`, `--report` bắt buộc truyền — không có chỗ nào trên đĩa ghi
   lại ba thứ đó. Đừng gõ tay chúng vào template: template dùng chung cho mọi
   app, mọi lượt. `delta` và cảnh báo capture thì builder tự đọc từ triage.

   Builder mặc định đọc `snapshots/` và ghi `out/` cạnh chính nó, nên đường dẫn
   trong lệnh trên tính từ `<repo>`.
3. Trước khi publish, hỏi xem app này đã có trang chưa:

   ```
   cd <repo> && <venv>/python tools/ad-checklist-diff/artifact_link.py \
     --package <package> --show
   ```

   Có link thì truyền vào `url` khi publish để giữ nguyên trang — người ta đã
   chia sẻ link đó rồi, tạo trang mới là link cũ lặng lẽ thành bản cũ. Chưa có
   thì publish mới.

4. Publish `<repo>/tools/ad-checklist-diff/out/<package>-artifact.html` bằng
   Artifact tool, rồi ghi lại link — **bước này bắt buộc, không phải tuỳ chọn**:

   Trước đó ghi kết quả đã chốt vào `<repo>/tools/ad-checklist-diff/out/<package>-findings.json`:
   `{"confirmed": [{"value": "<ID>", "placement": "<vị trí>"}], "disputed": <số>, "unresolved": <số>}`.
   Lệnh dưới đọc file này để báo Discord và ghi `docs/usage-log.md`; thiếu file thì
   chỉ báo phần tool tự biết.

   ```
   cd <repo> && <venv>/python tools/ad-checklist-diff/artifact_link.py \
     --package <package> --findings-json tools/ad-checklist-diff/out/<package>-findings.json \
     <url vừa publish>
   ```

   Lệnh này không bật browser. Nó gửi **đúng một** tin Discord kèm link (gộp số
   liệu, dòng confirmed, số dòng cần người xem) — người ta mở trang từ đó. Vẫn
   in URL ra trong lời báo để người dùng gửi cho ads-team.

Trang phải mở đầu bằng thống kê khớp/lệch rồi mới tới phần điều tra — builder
lo sẵn phần đó. Một báo cáo mở đầu bằng đúng một dòng lệch đọc như tool chỉ tìm
được một dòng, chứ không phải 71/72 khớp.

## 4. Báo cáo markdown

Ghi báo cáo vào `<repo>/plans/reports/` — đây là file mà bước 3 truyền vào
`--report`, nên viết nó trước khi dựng trang. Nhiều app thì viết **một** báo cáo
cho cả lượt, mỗi app một mục, và mọi trang đều truyền cùng file đó.

**Dừng ở đây. Không `git add`, không `git commit`, không `git push`.** Lượt audit
chỉ sinh ra file; đưa file nào vào lịch sử git là việc của người dùng, không
phải của command. Muốn commit thì người dùng sẽ tự nói.

## Báo lại

Nhiều app thì mở đầu bằng một bảng, mỗi app một dòng: package · khớp/tổng ·
confirmed / disputed / unresolved · tới Home chưa · link. Package bị loại ở
bước 1 nêu ngay dưới bảng, kèm lý do.

Nói rõ: bao nhiêu dòng khớp / lệch mỗi app, link artifact, và ba nhóm kết quả:

- `confirmed` -- có luận điểm, đã qua phản biện, luận điểm đứng
- `disputed` -- có luận điểm, phản biện làm nó đổ. **Cần người xem lại.**
- `unresolved` -- agent tự nhận không đủ bằng chứng, chưa từng qua phản biện
  (không có gì để phản biện). Cũng cần người xem, nhưng vì lý do khác hẳn.

App nào còn `disputed` / `unresolved` là việc để lại cho người. **Đừng gửi thêm
tin Discord**: tin `artifact_link.py` gửi ở bước 3 đã có "Cần người xem lại: n
dòng" và link — gửi tin nữa là link lặp lại trong kênh.

App nào nằm trong `clean` thì không còn dòng nào chưa kết luận -- nói thẳng là
sạch, đừng im lặng bỏ qua khiến người đọc tưởng nó bị lỗi.

**Checklist (sheet) là chuẩn** (user chốt 28/10/2026, thay cách phát biểu cũ "cần
ads-team xác nhận"): lệch thì báo **lỗi phía build**. Ô sheet trống mà build có giá trị
(FB App ID / Client Token), hoặc ID có trong build mà không có trong sheet (nhất là ID
đang load / hiện) cũng là lỗi build. `ad-checklist-diff` chỉ đối chiếu chiều sheet →
build, nên tự kiểm chiều ngược lại qua manifest (aapt2) + capture log.

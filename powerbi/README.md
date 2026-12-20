# Hướng dẫn Xây dựng Báo cáo Power BI — Dự án Olist E-Commerce DW & BI

Tài liệu này hướng dẫn từng bước kết nối **Power BI Desktop** với kho dữ liệu **MySQL 8.0 (`olist_dw`)** (hoặc bộ 13 file CSV sạch tại `powerbi/exports_csv/`), thiết lập chuẩn **Kimball Galaxy Schema (9 Dim + 4 Fact, 28 FK)**, nạp thư viện [measures.dax](file:///D:/e-comerce/ecom_project-main/powerbi/measures.dax) và hoàn thiện **1 Power BI Report gồm: 1 Trang Menu Index + 4 Trang phân tích chính `[D1–D4]` + 3 Trang Drill-through hỗ trợ**.

---

## Bước 1 — Nạp 13 bảng từ MySQL 8.0 (`olist_dw`) hoặc CSV sạch

### Cách A — Kết nối trực tiếp MySQL 8.0 *(khuyên dùng để demo trực tiếp trước giảng viên)*
1. Đảm bảo đã cài **MySQL Connector/NET** (từ MySQL Installer) nếu Power BI báo thiếu driver.
2. Mở **Power BI Desktop** → `Home` → `Get Data` → `More...` → `Database` → **`MySQL database`** → `Connect`.
3. Nhập:
   - **Server:** `localhost:3306`
   - **Database:** `olist_dw`
4. Chọn **Database** credentials → nhập `root` + mật khẩu MySQL local của máy bạn.
5. Chọn đủ **13 bảng** (9 Dim + 4 Fact):
   - **9 Dimension:** `dim_date`, `dim_time`, `dim_geography`, `dim_customer`, `dim_seller`, `dim_product`, `dim_order_status`, `dim_payment_type`, `dim_review_score`
   - **4 Fact:** `fact_order_fulfillment`, `fact_order_items`, `fact_payments`, `fact_reviews`
6. Nhấn **`Load`** (dữ liệu đã làm sạch và kiểm toán 12/12 PASS từ Python ETL).

### Cách B — Nạp từ 13 file CSV sạch *(nhanh, không phụ thuộc Connector, 100% đồng nhất dữ liệu)*
- `Get Data` → `Text/CSV` (hoặc `Folder` → `D:\e-comerce\ecom_project-main\powerbi\exports_csv\`) → nạp đủ 13 bảng trên.
- **Lưu ý Power Query:** Giữ cột `zip_code_prefix` (`dim_geography`, `dim_customer`, `dim_seller`) ở kiểu **Text** để không mất số `0` ở đầu (`01037`).

---

## Bước 2 — Cấu hình Model View (28 Quan hệ 1–*, 0 Fact–Fact FK)

1. Vào **Model View** → tắt `Autodetect new relationships` nếu Power BI tự nối nhầm.
2. **Đánh dấu bảng lịch (`Mark as Date Table`):** Chọn `dim_date` → `Table tools` → `Mark as date table` → chọn cột **`full_date`** (bắt buộc để hàm `SAMEPERIODLASTYEAR`, `DATEADD` chạy đúng!).
3. **Sắp xếp tháng/thứ đúng thứ tự (`Sort by Column`):**
   - `dim_date[month_name]` → Sort by `month`
   - `dim_date[day_name]` → Sort by `day_of_week`
   - `dim_time[hour_label]` → Sort by `hour_24`
4. **Thiết lập 28 quan hệ `1 : *` (Single direction: Dimension → Fact, TUYỆT ĐỐI KHÔNG nối Fact với Fact):**

| Bảng Fact | Quan hệ **Active** (nét liền) | Quan hệ **Inactive** (nét đứt — gọi qua `USERELATIONSHIP`) |
|---|---|---|
| `fact_order_items` *(8 FK)* | `purchase_date_key → dim_date[date_key]`<br/>`purchase_time_key → dim_time[time_key]`<br/>`customer_key → dim_customer[customer_key]`<br/>`customer_geo_key → dim_geography[geo_key]`<br/>`seller_key → dim_seller[seller_key]`<br/>`product_key → dim_product[product_key]`<br/>`status_key → dim_order_status[status_key]` | `seller_geo_key → dim_geography[geo_key]` |
| `fact_order_fulfillment` *(9 FK)* | `purchase_date_key → dim_date[date_key]`<br/>`purchase_time_key → dim_time[time_key]`<br/>`customer_key → dim_customer[customer_key]`<br/>`customer_geo_key → dim_geography[geo_key]`<br/>`status_key → dim_order_status[status_key]` | `approved_date_key → dim_date[date_key]`<br/>`carrier_date_key → dim_date[date_key]`<br/>`delivered_date_key → dim_date[date_key]`<br/>`estimated_date_key → dim_date[date_key]` |
| `fact_payments` *(5 FK)* | `purchase_date_key → dim_date[date_key]`<br/>`customer_key → dim_customer[customer_key]`<br/>`customer_geo_key → dim_geography[geo_key]`<br/>`status_key → dim_order_status[status_key]`<br/>`payment_type_key → dim_payment_type[payment_type_key]` | *(Không có)* |
| `fact_reviews` *(6 FK)* | `creation_date_key → dim_date[date_key]`<br/>`customer_key → dim_customer[customer_key]`<br/>`customer_geo_key → dim_geography[geo_key]`<br/>`status_key → dim_order_status[status_key]`<br/>`review_score_key → dim_review_score[review_score_key]` | `answer_date_key → dim_date[date_key]` |

---

## Bước 3 — Nạp Bộ DAX Measures & Tạo Thanh Trượt What-If

1. Tạo bảng rỗng chứa Measure: `Home` → `Enter Data` → đặt tên **`_Measures`** → `Load`.
2. Tạo từng Measure trong [measures.dax](file:///D:/e-comerce/ecom_project-main/powerbi/measures.dax) vào `_Measures`, gom vào 5 Display Folder (`01. D1 Kinh doanh & Thanh toan`, `02. D2 Nguoi ban & San pham`, `03. D3 Xu ly & Giao van`, `04. D4 Khach hang & Trai nghiem`, `05. Canh bao & Dinh dang`).
3. **Tạo Parameter What-If cho trang `[D3]`:**
   - `Modeling` → `New parameter` → **`Numeric range`**
   - Name: `Giam Tre Ban Giao` | Data type: `Decimal number` | Min: `0` | Max: `1` | Increment: `0.1` | Default: `0.3` → tích **Add slicer to this page** (định dạng `%`).
4. **Kiểm chứng số khớp 100% trước khi vẽ biểu đồ (tạo bảng Card test nhanh):**
   - `[Tổng Đơn Toàn Sàn]` = **`99.441`**
   - `[Số Đơn Có Dòng Hàng]` = **`98.666`**
   - `[Tổng GMV (BRL)]` = **`15.843.553,24`**
   - `[AOV — Giá Trị Đơn TB (BRL)]` = **`160,58`**
   - `[Tổng Giá Trị Thanh Toán (BRL)]` = **`16.008.872,12`**
   - `[Tỷ Lệ Giao Trễ — Mốc 00:00 (%)]` = **`8,11%`**
   - `[Tỷ Lệ Khách Mua Lại (%)]` = **`3,12%`**
   - `[Điểm Đánh Giá TB (CSAT)]` = **`4,09`** (`Đúng hạn 4,29` · `Trễ 2,57` · `Chưa hoàn tất 1,75`)

---

## Bước 4 — Bảng màu thống nhất & Bố cục 1 Report (Index + `[D1–D4]` + 3 Drill-through)

**Bảng màu thương hiệu (nhất quán 100% với 15 sơ đồ Draw.io):**
- Nền canvas: `#F8FAFC` | Nền thẻ/biểu đồ: `#FFFFFF` (viền `#E2E8F0`, bo góc `8px`)
- Navy chủ đạo: `#1B365D` | Xanh dương `[D1]`: `#1D5B9B` | Xanh lá `[D2]`: `#1B7A5C` | Cam `[D3]`: `#C26A1B` | Tím `[D4]`: `#6C3B8E`
- Đèn cảnh báo: Xanh `#15803D` | Vàng `#D97706` | Đỏ `#DC2626`

### 1. Trang `Index` — Menu Điều hướng
- Tiêu đề dự án, 4 thẻ nút điều hướng lớn (`Insert → Buttons → Navigator → Page navigator` hoặc 4 Button gắn `Action → Page navigation`) dẫn tới `D1`, `D2`, `D3`, `D4`.
- Thanh tóm tắt nhanh quy ước đọc cảnh báo (Xanh/Vàng/Đỏ) và 4 thẻ KPI tổng quan toàn sàn.

### 2. Trang `D1` — Kinh doanh & Thanh toán *(Tính chất: Theo dòng thời gian)*
- **Hàng KPI (5 Card):** `[Số Đơn Có Dòng Hàng]` (+ phụ chú `99.441` toàn sàn), `[Tổng GMV (BRL)]`, `[AOV — Giá Trị Đơn TB (BRL)]`, `[Tỷ Lệ Cước / GMV (%)]` *(gắn màu `[Màu Cảnh Báo — Tỷ Lệ Cước]`)*, `[Tổng Giá Trị Thanh Toán (BRL)]`.
- **Tầng trên (Kinh doanh):**
  - *Trái:* **Line Chart** `[Tổng GMV (BRL)]` theo `dim_date[full_date]` (lọc `2017-01` → `2018-08` để đường dự báo không bị nhiễu tháng thiếu!) → bật **`Analytics → Forecast`** (4 tháng, Seasonality = 12, Confidence = 95%) + **Trend line**.
  - *Phải:* **Clustered Column** so sánh cùng kỳ `2017` vs `2018` theo tháng (`month_name`, legend = `year`).
- **Tầng dưới (Thanh toán):**
  - *Trái:* **Donut Chart** `[Tổng Giá Trị Thanh Toán (BRL)]` theo `dim_payment_type[payment_type]`.
  - *Phải:* **Clustered Bar** `[Số Kỳ Trả Góp TB (Thẻ Tín Dụng)]` & `[Tỷ Lệ Cước / GMV (%)]` theo nhóm ngành hàng / vùng.
- **Slicer:** Năm/Tháng (`dim_date`), Vùng (`dim_geography[region]`), Trạng thái (`dim_order_status[order_status]`).

### 3. Trang `D2` — Người bán & Sản phẩm *(Tính chất: OLAP & Pareto ABC)*
- **Hàng KPI (5 Card):** `[Số Người Bán Hoạt Động]`, `[Số Shop Nhóm A (Top 80% Tiền Hàng)]` (`543`), `[% Tiền Hàng Từ Nhóm A]`, `[Số Sản Phẩm Phát Sinh Đơn]`, `[Số Sản Phẩm / Đơn (UPT)]`.
- **Giữa trái:** **Line and Clustered Column (Pareto)** — Trục X: `dim_product[product_category_name_english]` (Top 20), Cột: `[Tổng Tiền Hàng (BRL)]`, Đường: `[% Tích Lũy Pareto Ngành Hàng]` + đường tham chiếu `80%`.
- **Giữa phải:** **Filled Map / Shape Map Brazil** (`dim_geography[state]`, giá trị `[Tổng GMV (BRL)]`) + **Drill-down** `region → state → city`.
- **Dưới trái:** **Matrix Heatmap (OLAP)** — Hàng: `category_group → product_category_name_english` (bật Drill-down), Cột: `region`, Giá trị: `[Tổng GMV (BRL)]` + `[Tỷ Lệ Cước / GMV (%)]`.
- **Dưới phải:** **Scatter Chart** — X: `[Khối Lượng TB Sản Phẩm (g)]`, Y: `[Cước TB / Sản Phẩm (BRL)]`, Size: `[Tổng Tiền Hàng (BRL)]`, Details: `category_group`.

### 4. Trang `D3` — Xử lý đơn & Giao vận *(Tính chất: Dashboard Vận hành + What-If)*
- **Hàng KPI (5 Card):** `[Tỷ Lệ Giao Thành Công (%)]`, `[Tỷ Lệ Hủy & Không Khả Dụng (%)]`, `[TG Giao Hàng Toàn Trình TB (Ngày)]`, `[Tỷ Lệ Bàn Giao Trễ Hạn (%)]` *(gắn màu cảnh báo)*, `[Tỷ Lệ Giao Trễ — Mốc 00:00 (%)]` *(gắn `[Màu Cảnh Báo — Giao Trễ]` + `[Nhãn Cảnh Báo — Giao Trễ]`)*.
- **Giữa trái:** **Stacked Bar 3 chặng theo tháng** — `[TG Chuẩn Bị & Bàn Giao TB (Ngày)]` + `[TG Vận Chuyển ĐVVC TB (Ngày)]` (so sánh trực quan phần nào chiếm tỷ trọng lớn nhất).
- **Giữa phải:** **Conditional Table / Matrix** theo `dim_geography[state]` — `[Số Đơn Giao Hợp Lệ (Đủ Mốc)]`, `[Tỷ Lệ Giao Trễ — Mốc 00:00 (%)]` *(tô nền Đỏ >10%, Vàng 5–10%, Xanh ≤5%)*, `[Số Ngày Trễ TB (Nhóm Đơn Trễ)]`, `[Đơn Giao Chưa Hoàn Tất (Sau ĐVVC)]`.
- **Dưới trái:** **Clustered Column** so sánh `Nội bang (is_same_state=1)` vs `Liên bang (0)` về `[Tỷ Lệ Giao Trễ — Mốc 00:00 (%)]` & `[TG Giao Hàng Toàn Trình TB (Ngày)]`.
- **Dưới phải (Khối What-If nổi bật):** Thanh trượt `Giam Tre Ban Giao` + 2 Card `[Số Đơn Giao Trễ Cứu Được (What-If)]` & `[Tỷ Lệ Giao Trễ Dự Kiến (What-If %)]`.

### 5. Trang `D4` — Khách hàng & Trải nghiệm *(Tính chất: Phân tích Nguyên nhân & Phân khúc)*
- **Hàng KPI (5 Card):** `[Tổng Khách Hàng Thực]`, `[Tỷ Lệ Khách Mua Lại (%)]` *(gắn `[Màu Cảnh Báo — Khách Mua Lại]`)*, `[Số Đơn Có Đánh Giá]` *(phụ chú `[Số Bản Ghi Đánh Giá]`)*, `[Điểm Đánh Giá TB (CSAT)]` *(gắn `[Màu Cảnh Báo — CSAT]`)*, `[Tỷ Lệ Đánh Giá Thấp 1–2★ (%)]`.
- **Giữa trái:** **Clustered Column (3 nhóm trạng thái khảo sát)** — so sánh trực tiếp `[Điểm ĐG TB — Nhóm Giao Đúng Hạn]` (`4,29★`), `[Điểm ĐG TB — Nhóm Giao Trễ]` (`2,57★`), `[Điểm ĐG TB — Nhóm Chưa Hoàn Tất]` (`1,75★`).
- **Giữa phải:** **Bar Chart phân bố 1–5★** (`dim_review_score[score_label]` × `[Số Bản Ghi Đánh Giá]`) + Tooltip tùy biến.
- **Dưới trái:** **Donut + Bar** cơ cấu `dim_customer[customer_type]` (Mua 1 lần vs Mua lại) & khách mới theo `first_order_month`.
- **Dưới phải (Bảng Đề xuất Cảnh báo BI):** Top Bang / Ngành hàng có `[Tỷ Lệ Đánh Giá Thấp 1–2★ (%)]` > 18% (tô đỏ cảnh báo, nhấp chuột phải để Drill-through xem phản hồi).

### 6. 3 Trang Hỗ trợ (ẩn trên thanh tab khi Publish, chỉ mở qua Drill-through / Tooltip)
1. **`DT_Seller` (Hồ sơ Người bán & Ngành):** Kéo `dim_seller[seller_id]` và `dim_product[product_category_name_english]` vào vùng **Add drill-through fields here** → hiện chi tiết GMV, số đơn, tỷ lệ bàn giao trễ, sản phẩm bán chạy.
2. **`DT_LateOrders` (Chi tiết Đơn trễ & Ngoại lệ):** Kéo `dim_geography[state]` và `dim_order_status[order_status]` vào Drill-through → bảng chi tiết `order_id`, `actual_delivery_days`, `delivery_delay_days`, `is_seller_late`, `dq_timeline_error`.
3. **`DT_LowReviews` (Chi tiết Phản hồi 1–2★):** Kéo `dim_review_score[score_label]` và `dim_geography[state]` vào Drill-through → bảng chi tiết `order_id`, `review_score`, `has_comment`, `comment_length`, `response_hours`.

---

## Bước 5 — Publish lên Web & Lấy mã QR cho Slide
1. `Home` → **`Publish`** → chọn Workspace trên Power BI Service.
2. Mở báo cáo trên Power BI Service → `File` → `Embed report` → **`Publish to web (public)`** → copy link công khai.
3. Tạo mã QR từ link đó và chèn vào slide tổng kết Phần 3 để giảng viên quét và tương tác trực tiếp!

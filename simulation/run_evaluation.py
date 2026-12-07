"""Chạy đánh giá trên người dùng ảo và ghi kết quả vào evaluation/.

Ví dụ:  python simulation/run_evaluation.py --users 20 --days 20 --seed 7
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from simulation.simulator import POLICIES, learning_curve, load_catalog, make_users, run_policy, summarize  # noqa: E402

DESCRIPTIONS = {
    "Full": "Hệ thống đầy đủ: dự báo cá nhân hoá + Thompson Sampling cá nhân + lọc an toàn S5",
    "B-Rule": "Luật cố định: chọn mâm GL thấp nhất trong nhóm hợp khẩu vị, không học",
    "B-Pop": "Bandit và dự báo dùng chung cho mọi người (không cá nhân hoá)",
    "B-NoSafe": "Như Full nhưng tắt bộ lọc an toàn S5 (chỉ dùng trong mô phỏng)",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--days", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=ROOT / "evaluation")
    args = ap.parse_args()

    n_meals = args.days * 3
    catalog = load_catalog()
    users = make_users(args.users, n_meals, args.seed, catalog)
    args.out.mkdir(parents=True, exist_ok=True)

    summaries, curves = [], []
    for name, cfg in POLICIES.items():
        print(f"→ Đang chạy {name} …", flush=True)
        res = run_policy(name, cfg, users, args.days, seed=args.seed)
        s = summarize(res, n_meals)
        summaries.append(s)
        curves.extend(learning_curve(res, n_meals))
        print(
            f"   trong ngưỡng {s['in_range']:.1%} (cuối kỳ {s['in_range_late']:.1%}), hài lòng {s['satisfaction']:.3f}, "
            f"MAE {s['mae_first10']:.1f} → {s['mae_late']:.1f}, vi phạm {s['violations']}, {s['elapsed_s']:.0f}s",
            flush=True,
        )

    with open(args.out / "learning_curve.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["policy", "meal_index", "mae", "in_range", "satisfaction"])
        w.writeheader()
        w.writerows(curves)

    lines = [
        "# Kết quả đánh giá trên người dùng ảo",
        "",
        f"Sinh tự động bởi `simulation/run_evaluation.py` lúc {datetime.now():%Y-%m-%d %H:%M}.",
        f"Cấu hình: {args.users} người dùng ảo (típ 2), {args.days} ngày × 3 bữa = {n_meals} bữa/người, seed {args.seed}.",
        "Mọi hệ thống dùng chung một tập người dùng ảo, cùng chuỗi đường huyết trước ăn và cùng nhiễu (common random numbers).",
        "",
        "> Đây là kết quả trên **mô phỏng** với các giả định trong `simulation/simulator.py`. Nó chỉ cho biết thuật toán học "
        "được trong các giả định đó, **không** chứng minh hiệu quả lâm sàng.",
        "",
        "## Các hệ thống so sánh",
        "",
        *[f"- **{k}**: {v}" for k, v in DESCRIPTIONS.items()],
        "",
        "## Kết quả",
        "",
        "| Hệ thống | % bữa trong ngưỡng | % trong ngưỡng (1/3 cuối) | % vượt ngưỡng trên | Hài lòng TB (0–1) | Hài lòng (1/3 cuối) "
        "| MAE dự báo 10 bữa đầu (mg/dL) | MAE 1/3 cuối (mg/dL) | GL TB | Vi phạm ràng buộc cứng |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['policy']} | {s['in_range']:.1%} | {s['in_range_late']:.1%} | {s['above']:.1%} | {s['satisfaction']:.3f} "
            f"| {s['satisfaction_late']:.3f} | {s['mae_first10']:.1f} | {s['mae_late']:.1f} | {s['mean_gl']:.1f} | {s['violations']} |"
        )
    lines += [
        "",
        "Ghi chú cột:",
        "- *% bữa trong ngưỡng*: Gpost thật (do người dùng ảo sinh ra) nằm trong khoảng mục tiêu 80–180 mg/dL.",
        "- *Hài lòng*: mức hài lòng thật (không nhiễu) của người dùng ảo với mâm được phục vụ.",
        "- *MAE*: sai số tuyệt đối trung bình giữa dự báo và Gpost thật.",
        "- *Vi phạm ràng buộc cứng*: số mâm chứa chất gây dị ứng hoặc vượt lượng calo còn lại (mục tiêu = 0).",
        "",
        "Đường cong học theo từng bữa được lưu ở `learning_curve.csv`.",
    ]
    (args.out / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Đã ghi {args.out / 'results.md'}")


if __name__ == "__main__":
    main()

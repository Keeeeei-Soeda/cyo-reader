# cyo-reader

支払基金向け調剤レセプト電算ファイル（`RECEIPTY.CYO`）の**読み取り専用**変換ライブラリ。

レセコン差分を吸収する部品として独立させ、くつき薬局ダッシュボード（`kutsuki-pharm-csv-analytics`）からは変換後 CSV だけを読む。

## 仕様の正

- [記録条件仕様（調剤用）PDF](https://shinryohoshu.mhlw.go.jp/shinryohoshu/file/spec/R08bt1_4_kiroku_chozai.pdf)
- 項目定義: `src/cyo_reader/spec/r08_chozai.yaml`（PDFの版・ページを注記）
- 労災調剤（`RREYnnmm.CYO`）は対象外

## 個人情報

1. 本物の CYO・照合用元データは **リポジトリ外**（例: `~/kutsuki-private/cyo_raw/`）
2. `.gitignore` / `.cursorignore` で `*.CYO`・`data/private/` を除外（架空フィクスチャのみ例外）
3. 手元で `scripts/mask_cyo.py` を実行し、**伏せ字後だけ**を作業フォルダへ
4. 患者キー: `HMAC-SHA256(秘密値, 調剤録番号等)`。空なら氏名+生年月日+性別。秘密値は `.env`（コミットしない）

```bash
cp .env.example .env
# CYO_PATIENT_KEY_SECRET を設定
python3 scripts/mask_cyo.py ~/kutsuki-private/cyo_raw/RECEIPTY.CYO -o /tmp/masked.CYO
```

## セットアップ

```bash
python3 -m pip install -e ".[dev]"
pytest
```

## 公開画面

https://keeeeei-soeda.github.io/cyo-reader/docs/

ブラウザ内だけで CYO を読み取ります。選んだファイルは外部へ送りません。

## 手元の閲覧画面

手元のパソコンだけで動く画面です。氏名・生年月日（日）・保険者番号は表示しません。

```bash
python3 scripts/view_cyo.py ~/kutsuki-private/cyo_raw/RECEIPTY.CYO
```

ブラウザで http://127.0.0.1:8765/ を開きます。ファイルを指定しなければ、画面から CYO を選べます。
`.env` に秘密値がなければ、初回起動時に自動で作ります。

## 出力

- JSON: 構造確認用（入れ子）。氏名・生年月日（日）・保険者番号は含めない（anonymized）
- CSV: 1行＝調剤1回の薬1つ。UTF-8 BOM。列は指示書どおり

医薬品マスターは診療報酬情報提供サービスから**手元で**取得し `data/masters/` へ配置（ファイル名・版をここに追記する）。未配置でも変換は動く（医薬品名は空・件数レポート）。

## 段階

| 段階 | 内容 |
|---|---|
| 1 | 架空データで読み取り・木構造・伏せ字・テスト（本リポジトリの現状） |
| 2 | サンプル到着後の照合（`reports/sample_check.md`） |
| 3 | 剤形・用法・医薬品の名前引き |
| 4 | JSON/CSV 本出力の運用 |


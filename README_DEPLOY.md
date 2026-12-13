# CryptoCalc JP — 0円自動運用デプロイ手順（Cloudflare Pages × GitHub Actions）

## 1. GitHubリポジトリを作成してアップロード
1. GitHubで新規リポジトリ（例：`cryptocalc-jp`、PublicでもPrivateでも可）を作成します。
2. このZIPを解凍した中身（`index.html`, `data/`, `scripts/`, `.github/`）をそのままリポジトリのルートへプッシュします。

## 2. Cloudflare Pages で無料公開（0円）
1. [Cloudflare Dashboard](https://dash.cloudflare.com/) → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**。
2. 作成した `cryptocalc-jp` リポジトリを選択。
3. ビルド設定は **Framework preset: None / Build command: 空欄 / Output directory: `.`** にしてデプロイ。
4. `https://cryptocalc-jp.pages.dev/` のようなURLが自動発行されます。GitHub Actionsが30分おきに `data/market_snapshot.json` を更新すると、Cloudflare Pages側も自動で最新化されます。

## 3. X自動投稿BOTの有効化（X API Free・0円）
1. [X Developer Portal](https://developer.x.com/) でFreeプランのAppを作成し、**User authentication settings** を `Read and write` に設定して以下4つのキーを発行します。
2. GitHubリポジトリの **Settings → Secrets and variables → Actions → New repository secret** に以下5つを登録します：
   - `X_API_KEY`
   - `X_API_SECRET`
   - `X_ACCESS_TOKEN`
   - `X_ACCESS_SECRET`
   - `SITE_URL`（例：`https://cryptocalc-jp.pages.dev/`）
3. **Actions** タブから `Post Daily Crypto Summary to X` を手動実行（`Run workflow`）して、1回テスト投稿を確認すれば完了です。以降は毎日 **朝8:00 JST / 夜20:00 JST** に自動投稿されます。

## 4. ローカルでのテスト方法
```bash
python3 scripts/fetch_market_data.py
python3 scripts/post_to_x.py --dry-run
```
`data/latest_x_card.png` にX投稿用の図解画像が出力されます。

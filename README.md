# nekodrop-store

The official module store of [nekodrop](https://github.com/zheznanohana/nekodrop). nekodrop shows it in **Settings → Store**; every module here was reviewed by the maintainer before it was listed. How to write a module: [MODULE-GUIDE.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/MODULE-GUIDE.md).

nekodrop 的官方模块商店，显示在 nekodrop 的「设置 → 商店」里。这里的每个模块都经过维护者审核才上架。怎么写模块见 [MODULE-GUIDE.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/MODULE-GUIDE.md)。

## Submitting a module / 提交模块

1. **Source / 源码**: a pull request adding `plugins/<id>/` (the module folder, `plugin.json` at its root). / 提 PR，新增 `plugins/<id>/`。
2. **Mapping / 映射**: keep the module in your own repository and add `mappings/<id>.json`: / 模块留在你自己的仓库，新增 `mappings/<id>.json`：

   ```json
   { "repo": "you/your-module", "tag": "v1.0.0", "asset": "com.you.module-1.0.0.nekoplugin", "sha256": "…" }
   ```

   Each new version is a new pull request. / 每个新版本再提一次 PR。
3. **From the app / 从 App 上传**: nekodrop → Settings → Store → **Submit to the store…**. It opens the submission form here; drop the file in. A pull request is made from it automatically. / 「设置 → 商店 → 上传到商店…」会打开这里的提交表单，把文件拖进去，会自动生成 PR。

## Submitting a theme / 提交主题

A pull request adding `themes/<id>/` with `<id>.nekotheme` (single JSON or ZIP pack, as in nekodrop's [THEMES.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/THEMES.md)) and a `preview.png` (or `.jpg` / `.webp`, at most 2 MB). Check it first with `nekodrop.exe --validate-theme <id>.nekotheme`. Themes are listed in the same signed `index.json` (`"themes"`, `"type": "theme"`) and installed per user, without administrator rights.

提 PR 新增 `themes/<id>/`：`<id>.nekotheme`（单个 JSON 或 ZIP 包，格式见 [THEMES.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/THEMES.md)）和一张 `preview.png`（或 `.jpg` / `.webp`，不超过 2 MB）。提交前先用 `nekodrop.exe --validate-theme <id>.nekotheme` 检查。主题写在同一个签名的 `index.json` 里（`"themes"`，`"type": "theme"`），装在用户目录，不需要管理员权限。

## Review / 审核

Before merging, the maintainer reads the module: what it runs, the permissions it asks for and why, and where it sends data. Modules must use manifest `"api": 2`, may not use `org.nekodrop.` ids, and must name a publisher. A theme may contain only `theme.json`, a sandboxed `styles.xaml`, images in `assets/` and fonts in `fonts/` — no scripts or programs; `author` is required and the id must not be a built-in one. `tools/store.py validate` runs on every pull request.

合并前维护者会看：它运行什么、申请了哪些权限和原因、数据发到哪里。模块必须是 `"api": 2`，不能用 `org.nekodrop.` 开头的 id，必须写发布者。主题只能包含 `theme.json`、受沙盒限制的 `styles.xaml`、`assets/` 里的图片和 `fonts/` 里的字体，不能带脚本或程序；必须写 `author`，id 不能和内置主题重名。每个 PR 都会自动跑 `tools/store.py validate`。

## How the list is trusted / 目录怎么保证可信

After a merge, CI packs each module (published as a release `<id>-<version>`), pins its SHA-256 in `index.json` and signs `index.json` (`index.json.sig`, ECDSA P-256). nekodrop has the public key built in and ignores a list whose signature does not check, so mirrors can carry the files but cannot change them.

合并后 CI 打包每个模块（发布为 `<id>-<version>` 的 Release），把 SHA-256 写进 `index.json` 并签名。nekodrop 内置公钥，签名不对的目录直接忽略，所以镜像只能转发，改不了内容。

## Key rotation / 换密钥

nekodrop trusts two keys: the CI key (secret `STORE_SIGNING_KEY`) and an offline backup that never goes into CI. If the CI key is lost or leaked, sign `index.json` with the backup by hand (`openssl dgst -sha256 -sign backup.pem index.json | base64 -w0`), commit it as `index.json.sig`, and release a nekodrop that trusts a new pair. `index.json.sig` may hold one signature per line during the change.

nekodrop 信任两把密钥：CI 用的（secret `STORE_SIGNING_KEY`）和一把从不进 CI 的离线备用钥。CI 密钥丢失或泄露时，用备用钥手动签 `index.json`，再发一个信任新密钥对的 nekodrop。换钥期间 `index.json.sig` 可以每行一个签名。

## Maintainer setup / 维护者设置

- Secret `STORE_SIGNING_KEY`: the ECDSA P-256 private key (PEM) whose public key is in nekodrop's `StoreCatalog.cs`.
- Settings → Actions → General: allow GitHub Actions to create pull requests (for app submissions).
- Labels: `submission`.

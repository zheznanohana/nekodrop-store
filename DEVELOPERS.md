# 在 nekodrop 里开发原生插件应用

**适用：Windows 客户端 3.4.4+ · NPP v3 · nekopage/1。** [可编译的 Rust 清单应用](examples/checklist) ｜ [模块总指南](https://github.com/zheznanohana/nekodrop/blob/main/docs/MODULE-GUIDE.md) ｜ [提交商店](README.md#submitting-a-module--提交模块)

想做一个有自己侧栏入口、页面切换、表单和本地数据的小应用？插件进程保存业务状态，向宿主发送当前页面的 JSON；宿主用原生控件绘制，用户操作时把事件送回这个插件。换页只要再发一份页面。无需改客户端源码，也无需启动浏览器。这里没有 HTML、脚本或任意窗口嵌入。

## 1. 跑起示例

用 Windows、Rust 和 PowerShell，在商店仓库根目录执行：

```powershell
cd examples/checklist
cargo test --release --locked
cargo build --release --locked
$exe = ".\target\release\checklist.exe"
New-Item -ItemType Directory -Force dist | Out-Null
Copy-Item plugin.json,$exe dist
Compress-Archive -Path dist\plugin.json,dist\checklist.exe -DestinationPath checklist.zip -Force
Move-Item checklist.zip checklist.nekoplugin -Force
```

使用默认 Cargo 输出目录。若设了 CARGO_TARGET_DIR，请相应修改 $exe。将生成的包从客户端本地安装并启用，授予 `ui-bar`。打开「清单」，添加任务、勾选完成、切换「待完成」、清除已完成。重启后保留任务。示例仅用于本地开发，不在商店索引内。

只看布局：示例程序的 `--preview` 输出**页面对象**，不含 RPC 外壳。退出已运行的客户端后执行：

```powershell
[IO.File]::WriteAllText("$PWD\page.json", (& $exe --preview), [Text.UTF8Encoding]::new($false))
& "$env:ProgramFiles\nekodrop\nekodrop.exe" --demo --app-page "$PWD\page.json"
```

静态预览不启动插件，交互要用安装包测试。文件使用 UTF-8 无 BOM；若终端中文乱码，先把 [Console]::OutputEncoding 设为 UTF-8。

## 2. 从启动到首次点击

1. 复制 [plugin.json](examples/checklist/plugin.json)，改成自己的反向域名 ID、发布者、名称、版本和 exe 文件名。使用 `api: 3`、`kind: "integration"`、`minNekodrop: "3.4.4"`，权限声明 `["ui-bar"]`。入口和清单放在 ZIP 根目录。
2. 宿主启动插件并传入 `--data 目录`。把自己的文件保存在此目录，不依赖当前目录。标准输入输出为 UTF-8 JSON，每行一个对象，写完换行并 flush；日志走 stderr。
3. 收到 `{"do":"config","values":{}}` 后发送下方调用（示例为了阅读而换行，实际发一行）。每次递增整数 seq。使用 Rust SDK 时可调用 [PluginContext::set_page](https://github.com/zheznanohana/nekodrop/blob/main/rust/crates/nekodrop-plugin-sdk/src/lib.rs)，它只负责发送，不阻塞等待回复。
4. 检查 `do: "reply"` 的 seq、ok 和 error。**不要因收到回复再发页**。收到 `do: "quit"` 或 EOF 时保存并退出。

```json
{
  "call": "set_page", "seq": 1,
  "page": {
    "schema": "nekopage/1", "route": "home", "icon": "note",
    "sections": [{"title":"便签","rows":[
      {"kind":"input","id":"title","title":"内容","value":"明天再试"},
      {"kind":"checkbox","id":"pin","title":"置顶","checked":false}
    ]}],
    "footer": {"id":"save","label":"保存"}
  }
}
```

勾选后宿主发回：

```json
{"do":"ui_action","source":"page","route":"home","id":"pin","checked":true,"values":{"title":"明天再试"}}
```

用 route 和 id 匹配当前视图；丢弃过期事件。checked 是**新值**，仅勾选框和开关有它。普通按钮用同一事件但不带 checked。values 只包含本页文本框。键入不会自动提交；重绘、切页前先把输入保存到状态，下一页通过 value 回填。要撤下自己的入口，发送 `{"call":"set_page","seq":2,"page":null}`。

## 3. 页面字段速查

每个插件一个侧栏入口，名称来自清单。重复 set_page 原位替换。整个客户端最多并存 32 个入口。页面序列化后最多 65,536 字节。route 和 id 用 1–64 位 ASCII 字母、数字、点、下划线、连字符；同页操作 ID 不重复，输入框 ID 也不要重复。

|字段|格式和用途|
|---|---|
|schema / route|固定 `nekopage/1` / 自定路由名，例如 list、detail.2|
|icon|speed、folder、note、chart、cloud、phone、tools；省略使用默认图标|
|sections|1–24 组，每组可带 title（≤160 字节），必须有 rows 数组。全页合计 ≤120 行|
|message / footer|底部消息 ≤512 字节；可选一个按钮，放在客户端「完成」旁|
|通用行|title ≤120 字符，hint ≤1024 字节；文案尽量短。按钮含 id、非空 label（≤42 字符），可选 primary、disabled|

|行 kind|字段|
|---|---|
|row 或省略|普通标题、说明，buttons 最多两个|
|metric|大号数值 title 和说明 hint|
|input|id、value（≤200 字符），全页最多 16 个。明文，不用于口令|
|checkbox / switch|id、checked、disabled。收到事件后用新状态重绘|
|progress|percent 为 0–100 的整数|
|tabs / grid|buttons 最多 12 个，选中项设 primary。grid 的 columns 为 1–4，默认 3|

**权限边界**：页面只能请求自己的操作。第三方不传 native 或 bind，也不能通过控件直接执行命令。打开外部链接用 `open-url` 权限和 `open_url` RPC，按宿主确认流程执行；联网另需 `internet`。竞速的计时取证和配置快照是专用通道，不是公共 RPC。示例不需要网络或文件传输权限。

## 4. 发布和排查

- 没有入口：核对客户端版本、安装和启用状态、实际授予的权限、config 后有无 flush。检查 reply：字段长度、重复 id、未知 kind、错误的 schema 都可能导致拒收。
- 点击无反应：确认区分 source=page，事件的 route 与显示页面一致，回写了新页。耗时任务在后台做，不阻塞输入循环。
- 发布前测试浅色和深色、长文字、空数据、重复点击、卸载重装和权限撤销。导出或上传要有明确选择，错误后保留本地数据。
- 为自己的仓库建立 Release，上传版本化 .nekoplugin，通过 `Get-FileHash -Algorithm SHA256` 取得包摘要。按 [商店提交流程](README.md) 创建 mappings/&lt;id&gt;.json，填 repo、tag、asset、sha256，附源码和测试步骤。更新版本新建 PR，勿手改签名索引。

### iPhone 通知访问（3.5.9 预览版起）

需要 API 3、minNekodrop 3.5.9 及独立声明的 bluetooth 和 ancs 权限。用户应在商店中按插件版本确认，并在 iPhone 上允许共享通知。不得把通知内容写入诊断日志。详见 [插件 SDK](https://github.com/zheznanohana/nekodrop/blob/main/sdk/README.md)。

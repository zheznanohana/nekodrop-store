Module folders, one per module: plugins/<id>/ with plugin.json (api 2 or 3, entry.type "exe") and the native .exe at its root. For compiled binaries, prefer mappings/<id>.json pointing to a GitHub Release asset.
模块目录，每个模块一个文件夹：plugins/<id>/，根目录放 plugin.json（api 2 或 3，entry.type 为 "exe"）和入口 .exe。编译好的二进制文件建议改用 mappings/<id>.json 指向你仓库的 Release 附件。

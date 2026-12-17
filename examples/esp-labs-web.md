<!-- yunshu-summary:36a0b6ca937152175fcb2376253cf7be0765ca8dccbed5c1907ff65aa668b2e8 -->
在独立试用库登记 ESP32-S3 实验指南，用正反请求核对选择情况，再撤回登记。
<!-- /yunshu-summary -->
# 用 ESP32-S3 实验资料试一下按需选用

输入“我想在 ESP32-S3 上模拟用串口开关外接 LED，再读对应程序”，助手可以先找到实验指南的第 02 课，接着核对固件项目里的 `labs/02-led/src/main.cpp`。普通电脑的蓝牙设置问题继续按电脑环境处理。

[交互指南](https://github.com/agharsallah/esp-labs-web)和[固件示例](https://github.com/agharsallah/esp-labs)由 Abderrehmen Gharsallah 维护。本文使用独立的外部工具登记示例，两个上游项目及其依赖均由作者分别提供。在线使用可打开[第 02 课中文版](https://esp-labs-web.vercel.app/#/lessons/02?lang=zh)和[对应固件](https://github.com/agharsallah/esp-labs/blob/72f1fc1f5cb81a5fadb4ccc97b29bf5fc68fa30b/labs/02-led/src/main.cpp)。

## 在独立目录试用

在云舒仓库根目录运行下列命令。将 `LIBRARY` 换成独立试用库的绝对路径，把 `PROJECT` 换成已经存在的测试目录。查看登记和匹配结果不需要连接实物或启动网页。

```sh
python -B -X utf8 scripts/yunshu.py external add --library LIBRARY --input examples/esp-labs-web.json
python -B -X utf8 scripts/yunshu.py start --brief --offline --library LIBRARY --root PROJECT --project demo --query "ESP32-S3 怎样用串口控制外接灯"
python -B -X utf8 scripts/yunshu.py start --brief --offline --library LIBRARY --root PROJECT --project demo --query "电脑蓝牙耳机连不上"
```

第一条查询应在 `support.external` 里出现 `esp-labs-web`。第二条不应出现这项。助手按需打开资料，登记工具本身不会下载或运行上游程序。若需要本机运行，按[作者的构建说明](https://github.com/agharsallah/esp-labs-web/tree/f6450458b34dbcb07d462f8dc7807671ad660860)将两个仓库放在同一父目录，保留两个目录名。

从本次试用库移除登记可执行下面的命令。

```sh
python -B -X utf8 scripts/yunshu.py external remove --library LIBRARY --name esp-labs-web
```

接线和烧录前核对芯片、板卡修订和用户的 `PlatformIO` 工程。网页模拟、编译结果和实机运行分别验证。更多用法见[云舒本机工具说明](../references/runtime.md)。

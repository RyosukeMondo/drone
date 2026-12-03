
ドローン業界に入門するソフトウェアエンジニア向けシリーズの3本目です ([1本目: なぜ今ドローンか](https://qiita.com/rmondo/items/0b7945ee57b77851c145)、[2本目: ハードウェア編](https://qiita.com/rmondo/items/2fd27bcdb5d8a9f20492))。

バージョンはすべて、2026年12月3日時点の GitHub の最新リリースです。

:::note info
**この記事でわかること**

- フライトスタック (PX4 / ArduPilot) の違いとライセンス
- MAVLink・MAVSDK・ROS 2・DJI SDK の現在地
- 今選ぶべきシミュレータと、避けたい古い情報
- 地上局・業務アプリの定番と学ぶ順番
:::

## 全体像: 6つの層と、オープンソース / 商用

![ドローンのソフトウェアスタック。下からシミュレータ、フライトスタック、通信・ミドルウェア、機上アプリ、地上局・業務アプリ、クラウド・運航管理の6層。各層のオープンソースと商用の代表を並べた](https://ryosukemondo.github.io/drone/content/ja/starter/img/starter_stack.png)

はじめに一番大事なことを書いておきます。**ドローンのソフトウェアは「DJI の閉じた世界」と「PX4 / ArduPilot + MAVLink の開いた世界」に分かれています。** DJI の機体ではフライトスタックを書き換えられないので、開発は SDK の外側に限られます。開いた世界では、制御ループからクラウドまで全部いじれます。どちらの世界で働くかで、身につくスキルがかなり違います。

## 1. フライトスタック: 機体の「OS」

姿勢推定 (EKF)、姿勢・位置制御、飛行モード、フェイルセーフを担う、機体の頭脳にあたる部分です。

| スタック | 最新版 | ライセンス | 主な用途 |
|---|---|---|---|
| **PX4** | v1.18.0 (2026-11-24) | BSD-3-Clause | 産業機・研究。Dronecode 財団 (Linux Foundation) がホスト |
| **ArduPilot** | Copter-4.7.3 (2026-11-19) | GPL-3.0 | 産業機・ホビー。対応する機体の種類が非常に広い |
| Betaflight | 2026.12.1 (2026-12-02) | GPL-3.0 | FPV・レース (手動操縦) |
| INAV | 9.1.0 (2026-07-09) | — | FPV での GPS 航法 |
| Crazyflie | 2026.08 | — | 研究用の小型機 |

([PX4](https://github.com/PX4/PX4-Autopilot/releases/tag/v1.18.0)、[ArduPilot](https://github.com/ArduPilot/ardupilot/releases)、[Betaflight](https://github.com/betaflight/betaflight/releases)、[INAV](https://github.com/iNavFlight/inav/releases)、[Crazyflie](https://github.com/bitcraze/crazyflie-firmware/releases))

**PX4 と ArduPilot の違いは、技術よりライセンスで効いてきます。**

- PX4 は BSD ライセンスなので、企業が改造しても公開する義務がありません。だから商用製品の土台にしやすく、Auterion の AuterionOS は PX4 ベースです ([PX4 docs](https://docs.px4.io/main/zh/companion_computer/auterion_skynode))。2020年には米国防総省系の DIU が、政府調達向け小型機の標準に PX4 と MAVLink を選びました ([Auterion](https://auterion.com/the-u-s-government-standardizes-on-px4/))。
- ArduPilot は GPL なので、改造して配布すればソースの公開が必要です。そのかわり、コミュニティと「ArduPilot Partners」の企業群に支えられていて、対応する機体の幅広さ (マルチコプター・固定翼・VTOL・ローバー・潜水艇) は随一です。

フライトスタック以外では、DJI は完全なクローズドです。Skydio も自律飛行部分は非公開で、ACSL は自社開発のフライトコントローラ (ACSL AP3) を使っています。

## 2. 通信とSDK: 機体に話しかける方法

### MAVLink: 開いた世界の共通語

MAVLink は、PX4 と ArduPilot の両方が話す軽量なメッセージプロトコルです。2009年に登場し、現在は MAVLink 2 が主流です。MAVLink 2 ではメッセージIDが24ビットに広がり (MAVLink 1 は256種類まで)、パケット署名やメッセージ拡張にも対応しました ([mavlink.io](https://mavlink.io/en/guide/mavlink_2.html))。メッセージ定義の XML から C、C++、Python、Java、C#、JavaScript、Rust などのコードを生成できます ([mavlink.io](https://mavlink.io/en/))。

MAVLink を扱うライブラリには次のものがあります。

| ライブラリ | 状況 | 向いている用途 |
|---|---|---|
| **MAVSDK** | v4.3.0 (2026-11-27) | 高レベルAPI (離陸・ミッション・オフボード)。C++ が本体で、Python などのラッパーがある ([GitHub](https://github.com/mavlink/MAVSDK/releases)) |
| pymavlink | 現役 | 低レベル。メッセージを直接読み書きする。ログ解析やテストツールに |
| MAVROS | 現役 | ROS と MAVLink の汎用ブリッジ。ROS 1 時代の定番で、PX4 のドキュメントでは ROS 1 の項に置かれている |
| DroneKit-Python | 最後のリリースは2017年 (v2.9.1) | 古い記事によく出てくるが、新規採用は避けたい ([GitHub](https://github.com/dronekit/dronekit-python)) |

### PX4 と ROS 2: uXRCE-DDS

PX4 は ROS 2 と直接つながるために uXRCE-DDS を使います (ArduPilot にも ROS 2 向けの DDS インターフェース AP_DDS があります)。PX4 の内部メッセージ (uORB) が、そのまま ROS 2 のトピックとして見えるようになります ([PX4 docs](https://docs.px4.io/v1.18/en/middleware/uxrce_dds))。ROS 2 のディストリビューションは次のとおりです。

- **Humble:** LTS、2027年5月まで。Ubuntu 22.04 の PX4 環境ではまだ多い
- **Jazzy:** LTS、2029年5月まで
- **Lyrical Luth:** 最新の LTS。2026年5月リリースで、2031年5月まで ([ROS docs](https://docs.ros.org/en/lyrical/Releases/Release-Lyrical-Luth.html))
- **Kilted:** 非LTS。2026年11月末にサポート終了済み ([ROS PMC議事録](https://discourse.openrobotics.org/t/ros-pmc-minutes-for-november-24-2026/60237))

### DJI の SDK

| SDK | 状況 | 用途 |
|---|---|---|
| Mobile SDK v5 | 現行。**Android のみ** (iOS 版は v4 で更新停止) | スマホ/タブレットの操縦・業務アプリ。DJI 機の新規モバイルアプリは事実上 Android |
| Payload SDK | 3.15.0 (2025-12-11、DJI Developer サイト掲載) | 機体に載せる独自ペイロード (センサ・機器) の開発 |
| Onboard SDK | 4.1.0 (2021-02) で止まっている | 機能は Payload SDK に統合されたとされる。新規では使わない |
| Cloud API | 現行 | FlightHub 2 やドック連携など、クラウドから機体を扱う |

([DJI Developer](https://developer.dji.com/mobile-sdk/downloads))

Skydio は、クラウド向けの REST API ([Skydio Cloud API](https://github.com/Skydio/skydio-cloud-api-examples)) を公開しています。Auterion は ROS 2 上の C++ ライブラリとして Auterion SDK を提供しています ([Auterion docs](https://docs.auterion.com/app-development/auterion-sdk))。

## 3. シミュレータ: 実機の前にここで壊す

| シミュレータ | 状況 | 用途 |
|---|---|---|
| **Gazebo** (Harmonic / Jetty) | Harmonic は LTS で2029年5月まで、Jetty は LTS で2031年5月まで。Ionic は2026年12月に終了 | PX4 の標準。物理・センサ・カメラまで再現する ([gazebosim.org](https://gazebosim.org/docs/latest/releases/)) |
| Gazebo Classic | 2025年1月にサポート終了 | 古い記事の `gazebo` コマンドはこちら。新規では使わない |
| ArduPilot SITL | 現役 | ArduPilot 標準。Gazebo などとも連携できる |
| jMAVSim | 「コミュニティ保守、将来削除されうる」 | 軽量だが、新規には勧めにくい ([PX4 docs](https://docs.px4.io/v1.18/en/sim_jmavsim/)) |
| Pegasus Simulator | v5.1.0 (Isaac Sim 5.1 対応) | NVIDIA Isaac Sim 上の PX4。写実的なカメラ映像で知覚系を検証する ([Pegasus](https://pegasussimulator.github.io/PegasusSimulator)) |
| AirSim → Project AirSim | Microsoft 版はアーカイブ済み。後継は IAMAI が開発 | Unreal Engine ベース ([Microsoft Research](https://www.microsoft.com/en-us/research/project/aerial-informatics-robotics-platform/)) |

PX4 の SITL は Docker でも動きます。このシリーズの故障注入プロジェクトでは、PX4 v1.17.0 と Gazebo Harmonic を Docker で動かし、MAVSDK のアプリから操縦しています。

## 4. 地上局と業務アプリ: 人が触るソフトウェア

| 種類 | オープンソース | 商用 |
|---|---|---|
| 地上局 (GCS) | **QGroundControl** v5.1.5 (2026-10-01)、Mission Planner 1.3.83 (2025-09-10)、MAVProxy | DJI Pilot 2、UgCS、SENSYN CORE Pilot |
| 写真測量・3D化 | **WebODM / OpenDroneMap** v4.1.1 (2026-12-02) | Pix4D、DJI Terra、Agisoft Metashape |
| 機体管理・クラウド | — | DJI FlightHub 2、DroneDeploy、Auterion Suite |
| 運航管理 (UTM) | — | Terra UTM (Terra Drone)、KDDI スマートドローン |

([QGroundControl](https://github.com/mavlink/qgroundcontrol/releases)、[Mission Planner](https://github.com/ArduPilot/MissionPlanner/releases)、[WebODM](https://github.com/OpenDroneMap/WebODM/releases))

求人票で TypeScript や Android が求められているのは、主にこの層です。地図、点群、画像のビューア、ミッション計画のUI、レポート生成など、普通の Web・モバイル開発の技術がそのまま活きます。

## 5. 規格: リモートID

日本では、100 g以上の機体にリモートIDの搭載が原則必須です。電波で機体の登録記号を発信します。方式は Bluetooth 5.x Long Range、Wi-Fi Aware (NAN)、Wi-Fi Beacon です ([国交省様式](https://www.mlit.go.jp/koku/content/001478493.docx))。国際的には ASTM F3411-22a が、ブロードキャスト型とネットワーク型のリモートIDを定めています ([ASTM](https://store.astm.org/f3411-22a.html))。

## 6. 学ぶ順番のおすすめ

```
① PX4 SITL + Gazebo を Docker で起動   (無料、半日)
② QGroundControl でつないで手で飛ばす    (飛行モードとフェイルセーフを体で覚える)
③ MAVSDK (Python/C++) で離陸→四角形→着陸 (オフボード制御)
④ 故障を入れて、PX4 がどう振る舞うか確かめる ← ここが面白い
⑤ ULog を pyulog で読んで、判定を自動化する
⑥ 実機 (X500 V2 など) へ
```

④と⑤を実際にやったのが、このシリーズの本編です: [コンパニオンコンピュータが落ちたとき、PX4は何をするか — 故障注入SITLの10シナリオで確かめた](https://qiita.com/rmondo/items/d5082a9fccdb9f5b6461)

結果ページ (英語、3D再描画つき): https://ryosukemondo.github.io/drone/

## おわりに

このシリーズは、PX4 の故障注入プロジェクトを公開するにあたって、業界の地図を自分用に整理したものです。間違いや「現場ではこうだ」という指摘があれば、コメントで教えてください。

- 本編: [コンパニオンコンピュータが落ちたとき、PX4は何をするか](https://qiita.com/rmondo/items/d5082a9fccdb9f5b6461)
- 結果ページ (英語、3D再描画つき): https://ryosukemondo.github.io/drone/
- ソースコード: https://github.com/RyosukeMondo/drone

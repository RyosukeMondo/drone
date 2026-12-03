
ドローン業界に入門するソフトウェアエンジニア向けシリーズの2本目です。[1本目](https://qiita.com/rmondo/items/0b7945ee57b77851c145)では市場と制度を扱いました。今回はハードウェアです。

価格と仕様は、2026年12月3日時点でメーカーの公式ストアや発表を確認したものです。為替と値上げで動くので、目安として読んでください。

:::note info
**この記事でわかること**

- ドローンのハードウェアを4つの世界に分ける見方
- 価格帯ごとの定番機種と、重さで効く日本の規制
- 型式認証を取った機種の一覧 (2026年11月時点)
- Pixhawk 構成の標準形と、学習用キットの選び方
:::

## 全体像: 4つの世界がある

ドローンのハードウェアは、ソフトウェアとの関わり方で4つに分けると見通しがよくなります。

| 世界 | 代表 | ソフトウェアの関わり方 |
|---|---|---|
| **完成機 (DJIエコシステム)** | DJI Mini / Mavic / Matrice / Agras | 機体の中身は非公開。SDK とクラウドAPIの外側からアプリを作る |
| **非中国系の産業機** | Skydio、Parrot、ACSL、プロドローン | 各社独自のスタック、または PX4 ベース。政府・インフラ向け |
| **オープンハードウェア** | Pixhawk + PX4 / ArduPilot | 機体の中まで全部いじれる。研究・試作・独自機の土台 |
| **FPV / レース** | Betaflight + ExpressLRS | 手動操縦が中心。部品文化が強く、近年は軍事転用で注目 |

## 価格帯と重量: 規制は「重さ」で効いてくる

![主な機種を重量の対数軸に並べた図。100 gの機体登録ラインと25 kgの賠償保険ラインを示す](https://ryosukemondo.github.io/drone/content/ja/starter/img/starter_lineup.png)
*価格はDJI日本ストアの「より」表示。それ以外はメーカーや報道の発表値。DJI Agras T100 は空虚重量 (最大離陸重量は175 kg)。*

日本では、**機体の重さによって手続きが変わります**。100 g以上なら機体登録とリモートIDが必要です ([国土交通省](https://www.mlit.go.jp/koku/koku_ua_registration.html))。総重量25 kg以上の機体を飛ばす場合は、2025年10月から第三者賠償責任保険への加入が必須になりました (農業用に限りません) ([農林水産省](https://www.maff.go.jp/j/kanbo/smart/drone.html))。一方で、各社が「250 g未満」にこだわるのは主に海外の規制に合わせるためで、日本では249 gの機体でも登録が必要です。

### エントリー (〜15万円): DJI がほぼ独占

| 機種 | 発売 | 重量 | DJI日本ストア価格 |
|---|---|---|---|
| DJI Neo 2 | 2025-11 | 151 g | ¥38,390〜 |
| DJI Mini 4K | — | — | ¥42,680〜 |
| DJI Flip | 2025-01 | 249 g | ¥53,350〜 |
| DJI Mini 5 Pro | 2025-09 | 249.9 g | ¥106,700〜 |

DJI 以外では、HoverAir X1 PRO / PROMAX (約192 g、499〜699ドル) のような自撮り特化型もあります ([Notebookcheck](https://www.notebookcheck.net/HoverAir-X1-PRO-Max-A-rugged-DJI-Neo-alternative-with-8K-and-tracking-put-to-the-test.1369828.0.html))。

### ミドル (15〜30万円): 空撮・FPV

| 機種 | 重量 | DJI日本ストア価格 |
|---|---|---|
| DJI Avata 2 (FPV) | — | ¥120,120〜 |
| DJI Air 3S | — | ¥150,480〜 |
| DJI Mavic 4 Pro | 1,063 g | ¥277,200〜 |

([DJI日本ストア](https://store.dji.com/jp?set_region=JP)、[Mavic 4 Pro 仕様](https://www.dji.com/uk/mavic-4-pro/specs?set_region=GB))

### 産業用: 点検・測量・警備

| 機種 | メーカー | 重量 | 価格の目安 | 特徴 |
|---|---|---|---|---|
| Matrice 4E / 4T | DJI | 1,219 g | 販売店見積もり | 測量用 (4E) と赤外線 (4T)。4D/4TD は日本の第二種型式認証を取得 |
| Matrice 400 | DJI | 9.74 kg (最大離陸 15.8 kg) | 約1万ドル ([SCMP](https://www.scmp.com/tech/big-tech/article/3314015/drone-giant-dji-launches-us10000-enterprise-model-can-avoid-power-lines-night)) | 最大59分飛行、6 kgペイロード。M350 の後継 |
| Dock 3 | DJI | 55 kg (機体なし) | — | 無人で離着陸・充電するドローンポート |
| X10 | Skydio (米) | — | 販売店見積もり | 2026年7月に X10・Dock・R10 が Blue UAS (米政府調達リスト) 入り (軍用の X10D は2024年から) |
| Anafi UKR | Parrot (仏) | 959 g | 約1.5万ユーロ | ウクライナの戦場経験を反映 (2025-06) |

([Matrice 4 仕様](https://enterprise.dji.com/matrice-4-series/specs)、[Matrice 400 仕様](https://enterprise.dji.com/matrice-400/specs)、[Dock 3 仕様](https://enterprise.dji.com/dock-3/specs)、[Skydio Blue UAS](https://dronexl.co/2026/07/23/skydio-full-lineup-blue-uas-cleared-list/)、[Anafi UKR](https://euro-sd.com/2025/06/major-news/45104/parrot-unveils-anafi-ukr-drone/))

産業用の価格は販売店経由の見積もりが基本で、メーカー希望価格が出ていないことも多いです。

### 農業用

DJI Agras T100 は、散布タンク100 L、空虚重量75 kg、最大離陸重量175 kgです ([DJI](https://www.dji.com/ae/support/product/t100))。日本ではヤマハの FAZER R 系 (産業用無人ヘリ) も第二種型式認証を取得しています。

### 国産機と型式認証

国産機は台数では少数派ですが、型式認証の取得では先行しています。2026年11月18日時点の国交省の一覧 ([PDF](https://www.mlit.go.jp/koku/content/002048407.pdf)) は次のとおりです。

| 区分 | 機種 (認証番号順) |
|---|---|
| 第一種 | ACSL PF2-CAT3 (唯一。2023-03-13) |
| 第二種 | ソニー ARS-S1 (Airpeak S1)、センチュリー D-HOPE I-J01、Drone WORK System EGL49J-R1、イームズロボティクス E6150TC、エアロセンス AS-VT01K / AS-VT02K、**DJI Mini 4 Pro**、プロドローン PD4B-ML-Mark02、ヤマハ FAZER R 系・ヤンマー YF390AX 系、**DJI Matrice 4D / 4TD** |

ここで2点注意してください。ソニーの Airpeak S1 は2025年3月に販売を終了しています (修理受付は2030年3月まで。型式認証の有効期間は2026年12月21日まで) ([DroneLife](https://dronelife.com/2024/11/06/sony-ends-sales-of-airpeak-s1-drone-line))。また、DJI も日本の型式認証を取りに来ています。

ACSL のフライトコントローラは自社開発 (ACSL AP3) で、通信の暗号化を売りにしています ([ACSL資料](https://product.acsl.co.jp/en/wp-content/uploads/2023/04/230413_PF2-AE-Delivery_en.pdf))。国産機が PX4 / ArduPilot 系か独自かは機種ごとに違うので、決めつけないのが安全です。

## 開発者が触る部品: Pixhawk 構成の標準形

DJI の完成機は中を開けられません。機体の中までソフトウェアを書きたいなら、オープンハードウェアの構成が出発点になります。

![PX4の標準的な機体構成。フライトコントローラを中心にGNSS、ESC、送信機、地上局、コンパニオンコンピュータがつながる](https://ryosukemondo.github.io/drone/content/ja/starter/img/starter_devkit.png)

| 部品 | デファクト | 価格の目安 | メモ |
|---|---|---|---|
| フライトコントローラ | Pixhawk 規格 (FMUv6C / FMUv6X)。Holybro Pixhawk 6C / 6X、CubePilot Cube Orange+ | Pixhawk 6X: Holybro 直販 $422.99、Cube Orange+: 販売店で約$300 | 規格は Dronecode が公開 (DS-012 FMUv6X、DS-018 FMUv6C、DS-010 Autopilot Bus) ([Dronecode](https://dronecode.org/?p=6127)) |
| コンパニオンコンピュータ | NVIDIA Jetson Orin、Raspberry Pi 5、ModalAI VOXL 2 | Jetson Orin Nano Super 開発キット: $249 → **$399 に値上げ** (2026-07)。Pi 5 8GB: 発売時 $80 → 2026年4月に $175 | メモリ価格の高騰で SBC がこの1年で大きく値上がりした ([CNX Software](https://www.cnx-software.com/2026/07/22/nvidia-increases-the-price-of-jetson-modules-and-devkits-by-up-to-101/)、[CNX Software](https://www.cnx-software.com/2026/04/28/what-a-difference-two-years-make-comparing-sbc-prices-in-2024-and-2026/)) |
| GNSS (RTK) | u-blox ZED-F9P、後継の ZED-X20P | X20P モジュール単体で約$174 (DigiKey) | センチメートル級の測位。測量や精密着陸に使う ([SparkFun](https://www.sparkfun.com/sparkpnt-gnss-flex-module-zed-x20p.html)) |
| 送信機の無線 | ExpressLRS (オープンソース、GPL-3.0、2.4 GHz / 900 MHz 帯) | — | 日本の2.4 GHz帯は技適が必要。900 MHz帯は日本の電波法との関係を個別に確認すること ([GitHub](https://github.com/ExpressLRS/ExpressLRS)) |
| FPV 映像 | 5.8 GHz アナログ / デジタル | — | 日本で5.8 GHzの映像伝送を趣味で使うにはアマチュア無線の免許と開局が必要で、業務には使えない。業務用には5.7 GHz帯の「無人移動体画像伝送システム」(陸上特殊無線技士＋無線局免許) がある ([総務省](https://www.soumu.go.jp/johotsusintokei/whitepaper/ja/r08/html/nd223430.html)) |

## 学習用の開発キット

| キット | 価格 | 向いている人 |
|---|---|---|
| **SITL (PX4 + Gazebo)** | **無料** | 全員。まずここから |
| Bitcraze Crazyflie 2.1 Brushless | $480 | 室内で群制御や研究をしたい人。手のひらサイズ ([Bitcraze](https://store.bitcraze.io/products/crazyflie-2-1-brushless)) |
| Holybro X500 V2 PX4 開発キット | $769 (Holybro 直販) | PX4 の実機を組み立てたい人。SITL のモデル (x500) と同じ機体 ([Holybro](https://holybro.com/products/px4-development-kit-x500-v2)) |
| ModalAI Starling 2 Max | 発売時 $2,999.99 | VIO・自律飛行の研究。VOXL 2 (15 TOPS) 搭載、NDAA 準拠 ([ModalAI](https://modalai.com/starling-2-max)) |

いちばんのおすすめは、**SITL で飛ばして壊すところまでやってから実機を買う**ことです。PX4 の SITL で使う機体モデル `x500` は、Holybro X500 V2 と同じ形です。シミュレーションで書いたコードを、ほぼそのまま実機に持っていけます。

次は[ソフトウェア編](https://qiita.com/rmondo/items/cdef1b0d0ab29f42570c)で、この機体の上で何が動いているかを見ていきます。

## おわりに

このシリーズは、PX4 の故障注入プロジェクトを公開するにあたって、業界の地図を自分用に整理したものです。間違いや「現場ではこうだ」という指摘があれば、コメントで教えてください。

- 本編: [コンパニオンコンピュータが落ちたとき、PX4は何をするか](https://qiita.com/rmondo/items/d5082a9fccdb9f5b6461)
- 結果ページ (英語、3D再描画つき): https://ryosukemondo.github.io/drone/
- ソースコード: https://github.com/RyosukeMondo/drone

# 入門シリーズ: SNS投稿シート (X / LinkedIn)

## 【2026年版】なぜ今ドローンか — ソフトウェアエンジニアのための市場・制度・地政学まとめ

記事: https://qiita.com/rmondo/items/0b7945ee57b77851c145

### X (スレッド)

**1/3**

ソフトウェアエンジニアが今ドローン業界を見るべき理由を、出典付きでまとめました🧵

① 市場: 日本は2025年度4,973億円見込 (+13.8%)。伸びの中心は機体ではなく「サービス」(2,711億円)
② 制度: レベル4・型式認証が稼働
③ 地政学: 米FCCが外国製の新機種を止めた

**2/3**

意外だったこと: レベル4で飛ばせる型式認証機は、2026年11月時点でまだ1型式 (ACSL PF2-CAT3) だけ。

第二種は14件あり、DJI Mini 4 Pro や Matrice 4D/4TD も入っている。DJIも日本の型式認証を取りに来ている。

**3/3**

求人票を読むと、入口の共通項は「PX4/MAVLinkで機体を動かせて、C++かPythonで書ける」。

アプリ側はTypeScript・Androidの普通のWeb/モバイル開発。

実機の前に、PX4 SITLは無料でノートPCで動く。
https://qiita.com/rmondo/items/0b7945ee57b77851c145
#ドローン #PX4

### LinkedIn

ソフトウェアエンジニアの目線で、ドローン業界の「今」を出典付きで整理しました (2026年12月時点)。

■ 市場: 日本のドローンビジネスは2025年度4,973億円の見込み (+13.8%)。うち過半の2,711億円がサービス (点検・測量・物流など) で、ソフトウェアが価値を生む領域です。ただし2030年度予測は1兆195億円から9,544億円へ下方修正されており、過熱ではなく着実な成長と見ています。

■ 制度: レベル4 (有人地帯の目視外飛行) が可能になり、型式認証も第一種1件・第二種14件まで進みました。目視外が広がるほど、通信途絶や故障時の振る舞い (フェイルセーフ) の設計が中心課題になります。

■ 地政学: 米FCCは2025年12月に外国製ドローンの新機種認可を停止。日本でも国産化が経済安全保障の課題です。DJIの外側で機体を作り、検証できる人材の価値が上がっています。

求人票を読む限り、入口は「PX4/MAVLink + C++/Python」。私は実機の前にSITLで故障注入から始めました。

https://qiita.com/rmondo/items/0b7945ee57b77851c145

#ドローン #PX4 #ロボティクス #キャリア

## 【2026年版】ドローンのハードウェア地図 — DJI・産業機・Pixhawk・FPVの定番と価格帯

記事: https://qiita.com/rmondo/items/2fd27bcdb5d8a9f20492

### X (スレッド)

**1/3**

ドローンのハードウェアを「ソフトウェアとの関わり方」で4つに分けると見通しが良くなる🧵

・DJI完成機: 中は非公開、SDKの外側から
・非中国系産業機: Skydio/Parrot/ACSL
・オープンHW: Pixhawk+PX4/ArduPilot
・FPV: Betaflight+ExpressLRS

**2/3**

日本では規制が「重さ」で効く。

100 g以上: 機体登録+リモートID
25 kg以上: 賠償保険が必須 (2025-10〜)

249 gの機体も日本では登録が要る。「250 g未満」は主に海外規制向けの線。

**3/3**

開発者が中まで触れるのはPixhawk構成。

ただし値上げに注意: Jetson Orin Nano Superは$249→$399、Raspberry Pi 5 8GBは$80→$175。

おすすめはSITLで飛ばして壊してから、同じ形のX500 V2を買うこと。
https://qiita.com/rmondo/items/2fd27bcdb5d8a9f20492
#ドローン #Pixhawk

### LinkedIn

ドローンのハードウェアを、ソフトウェアエンジニアの目線で地図にしました (2026年12月時点、価格・仕様は出典付き)。

ポイントは「ソフトウェアとの関わり方」で4つの世界に分かれることです。
1. DJIの完成機: 機体の中は非公開。SDKとクラウドAPIの外側からアプリを作る
2. 非中国系の産業機: Skydio、Parrot、ACSLなど。政府・インフラ向け
3. オープンハードウェア: Pixhawk + PX4/ArduPilot。制御ループまで触れる
4. FPV: Betaflight + ExpressLRS

日本では型式認証が進み、第二種にはDJI Mini 4 ProやMatrice 4D/4TDも入りました。一方、レベル4で飛ばせる第一種は依然としてACSL PF2-CAT3の1型式のみです。

開発用部品はこの1年で値上がりが目立ちます (Jetson Orin Nano Super $249→$399)。まずは無料のSITLから始めるのが合理的です。

https://qiita.com/rmondo/items/2fd27bcdb5d8a9f20492

#ドローン #ハードウェア #Pixhawk #PX4

## 【2026年版】ドローンのソフトウェア地図 — PX4/ArduPilot・MAVLink・ROS 2・Gazebo・DJI SDKの現在地

記事: https://qiita.com/rmondo/items/cdef1b0d0ab29f42570c

### X (スレッド)

**1/3**

ドローンのソフトウェアは「DJIの閉じた世界」と「PX4/ArduPilot+MAVLinkの開いた世界」に分かれる🧵

2026年12月時点の最新版:
PX4 v1.18.0 (BSD-3)
ArduPilot Copter-4.7.3 (GPL-3)
MAVSDK v4.3.0
QGroundControl v5.1.5

**2/3**

古い記事の罠:
・Gazebo Classicは2025年1月にEOL
・DroneKit-Pythonの最後のリリースは2017年
・DJI Onboard SDKは4.1.0で停止
・DJI Mobile SDK v5はAndroidのみ
・ROS 2 Kiltedはサポート終了済み

今からならGazebo Harmonic + uXRCE-DDS。

**3/3**

PX4とArduPilotの違いは技術よりライセンスで効く。

BSDのPX4は商用製品の土台にしやすく (AuterionOS、米DIUのBlue sUAS)、GPLのArduPilotは対応機体の幅が随一。

おすすめの学習順も載せた。
https://qiita.com/rmondo/items/cdef1b0d0ab29f42570c
#PX4 #ArduPilot #ROS2

### LinkedIn

ドローンのソフトウェアスタックを6層 (シミュレータ / フライトスタック / 通信 / 機上アプリ / 地上局 / クラウド) に分け、オープンソースと商用の定番をまとめました。バージョンは2026年12月時点のGitHub最新リリースです。

押さえておきたい3点:
・業界は「DJIの閉じた世界」と「PX4/ArduPilot + MAVLinkの開いた世界」に分かれる。どちらで働くかで身につくスキルが大きく違う
・PX4 (BSD) とArduPilot (GPL) の違いは、技術よりライセンスで効く
・古い情報に注意。Gazebo Classic・DroneKit・DJI Onboard SDKは新規採用を避け、Gazebo Harmonic、uXRCE-DDS、MAVSDKを選ぶ

求人票でTypeScriptやAndroidが求められるのは地上局・業務アプリの層で、Web/モバイルの経験がそのまま活きます。

https://qiita.com/rmondo/items/cdef1b0d0ab29f42570c

#PX4 #ArduPilot #ROS2 #ドローン #ソフトウェア開発

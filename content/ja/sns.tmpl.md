# SNS投稿（X / LinkedIn）

## X 1（動画つき）

コンパニオンコンピュータを飛行中に10通りの方法で壊してみた（PX4 v1.17 SITL）。

黙れば、PX4は {process_kill.detect_s} 秒で検知して帰還する。
固まって最後の速度指令を送り続けると、検知されずに {frozen.excursion_m} m 飛んでいく。

全部ULogから判定。
https://ryosukemondo.github.io/drone/
#PX4 #ドローン #MAVSDK

## X 2

意外だったこと：オフボード喪失時の設定は「Position」なのに、実際はReturnで帰ってきた。

RCが無いと、PX4はRC喪失時の動作に置き換える（failsafe.cpp:664）。
設定値ではなくログで確かめる。
#PX4

## X 3

リンクが10秒切れて戻ると、PX4はオフボードに戻る。
コンパニオンは古い計画のまま飛行を再開して、違う場所に降りた。

対策：テレメトリが0.5秒途絶えたら「制御を失った」とみなして黙る。
#ドローン開発

## LinkedIn

PX4のオフボード制御で「コンパニオンが落ちたら何が起きるか」を、SITL上で10通りの故障を注入して確かめました。

- プロセス停止・リンク断は約{process_kill.detect_s}秒で検知され、Returnに遷移します。
- 判断ループのハングは検知されません。MAVSDKが最後のSetpointを再送し続けるためです。そこで外部スーパーバイザが「固まった」を「黙った」に変換します。
- リンク復帰時にPX4がオフボードへ戻る挙動への対策も入れました。

判定ロジックは別系統のAIに敵対的レビューさせ、指摘はすべて回帰テスト化しています。

結果ページ: https://ryosukemondo.github.io/drone/
コード: https://github.com/RyosukeMondo/drone

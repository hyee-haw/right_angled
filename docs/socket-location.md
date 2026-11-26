# ソケット座標と内部オフセット

`get_socket_location()` は Blender の内部メモリを参照します。読み取りは
[`socket_location.py`](../socket_location.py) に隔離し、
[`node_geometry.py`](../node_geometry.py) で UI スケールを補正しています。

1. `socket.as_pointer()` を `bNodeSocket` の先頭アドレスとして扱う。
2. `runtime` オフセットの位置から `bNodeSocketRuntime` のポインターを読む。
3. その先頭から `location` オフセットの位置にある 2 個の `float` を読む。

Blender はソケットの位置を[描画処理中に計算][draw]します。未描画のツリーでは
値が有効でなく、描画更新前は古い値の可能性があります。

## 現行のオフセット

以下は従来のコードが選ぶ値であり、各環境での動作保証ではありません。単位は
バイトです。Blender 4.4 未満にも従来どおり 5.1 未満の値を使いますが、
アドオンの最低対応バージョンは 4.4 です。

| Blender | `runtime` | `location`（Windows 以外） | `location`（Windows） |
|---|---:|---:|---:|
| 4.4〜5.0 | 520 | 16 | 24 |
| 5.1 | 456 | 16 | 24 |
| 5.2 以降 | 456 | 24 | 32 |

5.2 以降の値を将来のバージョンにも使うのは、従来の動作を維持するためです。
将来のレイアウトが同じであることを保証するものではありません。「Windows
以外」も OS や CPU アーキテクチャを問わず正しいと確認された値ではありません。

## ソース上の根拠

- [`bNodeSocket`][socket-44] の `runtime` は runtime 構造体へのポインターです。
- 5.0 にあった [`short_label[64]`][socket-50] が
  [5.1 の構造体][socket-51] ではなくなっています。`runtime` のオフセットが
  64 バイト減ったことを説明する有力な根拠です。
- [`bNodeSocketRuntime`][runtime-44] には `location` があります。
  [5.2 の構造体][runtime-52] では、その前に `UString identifier_ustr` が
  追加されています。`location` のオフセットが 8 バイト増えたことの有力な
  説明ですが、対象ビルドで `UString` の実サイズを直接測定していません。
- runtime 構造体は空の基底クラスを複数継承しています。MSVC の模擬構造体で
  先頭フィールドが 8 バイト後ろに配置されることを確認しましたが、実際の
  Blender バイナリのフィールド配置を測定したものではありません。

  ## Blender ソースの比較

  開発用の [`inspect_socket_layout.py`](../tools/inspect_socket_layout.py) は、
  公式 GitHub から指定したリリースタグのソースを取得し、比較します。
  例えば、以下は Blender 5.1.0 と 5.2.0 の比較です。

  ```powershell
  uv run python tools\inspect_socket_layout.py --base v5.1.0 --target v5.2.0
  ```

  取得にはインターネット接続が必要です。`--base` には既に調査したリリース、
  `--target` には新たに調査するリリースのタグを指定します。
  スクリプトは、対象ファイルの変更、構造体と関連クラスの差分、
  両バージョンのオフセット概算と差分を表示します。ファイルの変更には
  ソケットと無関係な変更も含まれます。`UString` や基底クラスは、既知の
  定義と一致する場合のみサイズを仮定します。

  予測は、ポインターが 8 バイト、基本型が一般的な 64 ビット配置であること、
  非 Windows では空基底を最適化し、Windows では 2 つの空基底が領域を占める
  ことなどを仮定しています。`UString` は 8 バイト、`float2` は 2 個の
  4 バイトの `float` と仮定します。これらは実ビルドの保証ではありません。

  未対応の型や構文、未知の関連クラス定義などを検出した場合は、該当バージョンの
  概算を行わず、理由を表示して終了コード 1 を返します。ソース取得エラーも
  終了コード 1 です。比較可能な構造体の差分は、概算できない場合も表示します。
  対象外の依存ファイルや、構造体外の条件付きコンパイルなどを網羅していないため、
  変更が表示されなくてもレイアウトが不変であるとは判断できません。表示された
  変更と仮定を確認し、実際の Blender で動作を検証してください。スクリプトは
  アドオンのオフセットを変更しません。

  スクリプトのテストは Blender を起動せずに実行できます。

  ```powershell
  uv run python -m unittest discover -s tests -p test_inspect_socket_layout.py -v
  ```

## 検証状況と注意

Windows の Blender 4.4.3、4.5.4、5.0.1、5.1.2、5.2.2、5.3.0 で UI
テストを実行し、right-angled connection を含むケースが成功しています。
このテストの位置判定には同じ座標取得処理も使っています。別のケースでは、
取得した入出力ソケットの座標をノードの位置・寸法と比較し、ノード移動後の
追従も確認しています。
これらは実バイナリのオフセットの厳密な証明ではありません。
Windows の Blender 4.4.3 と 5.3.0 では、隔離された設定で UI スケール
1.25（実効 DPI スケール約 1.56）も UI テストで確認しました。その他の
スケールや環境で同じ実効 DPI スケールになることは保証しません。

サポート対象外の Windows の Blender 4.2.23 LTS では、
UI スケール 1.25 の Node Editor で
ソケット座標がノードの端付近にあり、ノード移動にも追従することを確認しました。
一方、right-angled connection は Blender 4.2 のノードに `location_absolute`
が存在せず、エラーで中止されました。Windows 以外の UI では確認していません。

Linux と macOS はサポート対象から除外せず、未検証であることと問題の報告先を
README に記載します。新しい Blender はリリース後に動作を確認し、問題があれば
対応します。

これらのオフセットは Blender の内部構造、ABI、アーキテクチャ、ビルド設定に
依存します。非 null ポインターであっても有効とは限らず、`ctypes` による
不正なメモリ読み取りは Python の例外では捕捉できず、Blender がクラッシュ
する可能性があります。

[draw]: https://github.com/blender/blender/blob/v5.3.0/source/blender/editors/space_node/node_draw.cc#L545
[socket-44]: https://github.com/blender/blender/blob/v4.4.3/source/blender/makesdna/DNA_node_types.h#L122
[socket-50]: https://github.com/blender/blender/blob/v5.0.0/source/blender/makesdna/DNA_node_types.h#L170
[socket-51]: https://github.com/blender/blender/blob/v5.1.0/source/blender/makesdna/DNA_node_types.h#L1386
[runtime-44]: https://github.com/blender/blender/blob/v4.4.3/source/blender/blenkernel/BKE_node_runtime.hh#L217
[runtime-52]: https://github.com/blender/blender/blob/v5.2.0/source/blender/blenkernel/BKE_node_runtime.hh#L264

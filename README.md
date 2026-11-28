# Codex 執筆セットアップ

Claude Code / Gemini (Antigravity) で使っている執筆環境を Codex に移植したものです。
目的は「Codex専用の別環境を作る」ことではなく、同じ rules / skills / templates を使って、3つのエージェントを比較しながら執筆できるようにすることです。

## 位置づけ

このリポジトリは **Codex adapter の第一版**です。

- `rules/`: 執筆環境そのもの。Claude / Gemini / Codex でできるだけ共通化する
- `skills/`: 執筆ワークフロー。Codex の Skill 形式に合わせる
- `templates/`: 新規プロジェクト用の雛形
- `AGENTS.md`: Codex のグローバル指示入口
- `config.sample.toml`: Codex 固有設定のサンプル。必要最小限から始める（実ファイルの `config.toml` は Codex が書き換えるため Git 管理外）
- `hooks.json`: Codex の SessionStart hook
- `hooks/`: hook の実装
- `scripts/`: Codex のセッションログを Markdown に変換する補助スクリプト

Claude Code の `settings.json` にあった権限・sandbox・statusline などは、そのまま移植していません。Codex で同等の機能が必要になった時点で、Codex の仕組みに合わせて追加します。

## インストール

`~/.codex` をこのリポジトリへのシンボリックリンクにする運用を想定しています。

```bash
# 既存の ~/.codex がある場合は、まずバックアップ
mv ~/.codex ~/.codex.bak

# リポジトリを配置した場所から
ln -s ~/_src/dot-codex ~/.codex

# config.toml は Git 管理外なので、サンプルからコピーして作る
cp ~/.codex/config.sample.toml ~/.codex/config.toml
```

既存の Codex 設定を残したい場合は、丸ごと置き換えず、必要なファイルを個別に移植してください。

## ディレクトリ構成

```text
~/.codex/
  AGENTS.md                 グローバル設定
  config.sample.toml        Codex固有設定のサンプル
  config.toml               Codex固有設定（Git管理外）
  hooks.json                Codex hooks
  skills-reference.md       スキル一覧
  rules/
    writing-workflow.md     執筆ワークフロー
    novel-dna.md            小説の作風DNA
    technical-dna.md        技術書の作風DNA
    llm-wiki-workflow.md    LLM Wiki の運用ルール
    private/                非公開の個人用ファイル（Git管理外）
  context/
    persona.md              ユーザー個人のコンテキスト（Git管理外）
  hooks/
    session-start.sh        セッション開始時の引き継ぎ表示
  scripts/
    export-transcript.py    CodexセッションログのMarkdown変換
    validate-setup.py       公開ファイルの整合性チェック
  skills/
    novel-init/             小説プロジェクト初期化
    tech-init/              技術書プロジェクト初期化
    llm-wiki-init/          LLM Wiki プロジェクト初期化
    brainstorm/             アイデア出し
    outline/                章立て作成
    draft/                  初稿生成
    polish/                 推敲
    synopsis/               あらすじ生成
    check-text/             誤字・用語チェック
    check-style/            文体チェック
    check-copyright/        著作権チェック
    end/                    セッション終了・引き継ぎ
  templates/
    novel/                  小説プロジェクト雛形
    technical/              技術書プロジェクト雛形
    llm-wiki/               LLM Wiki プロジェクト雛形
```

Codex は `~/.codex/AGENTS.md` をグローバル指示として読み込みます。プロジェクト側の `AGENTS.md` と組み合わせて使えます。

## 新規プロジェクトの始め方

### 小説

```bash
mkdir project-name && cd project-name
codex
```

Codex に `$novel-init` を依頼します。

### 技術書

```bash
mkdir project-name && cd project-name
codex
```

Codex に `$tech-init` を依頼します。

### LLM Wiki

```bash
mkdir project-name && cd project-name
codex
```

Codex に `$llm-wiki-init` を依頼します。

## スキル

スキル名は Claude Code の `/draft` のような slash command から、Codex の `$draft` 形式へ寄せています。

```text
$novel-init
$tech-init
$llm-wiki-init
$brainstorm
$outline
$draft
$polish
$synopsis
$check-text
$check-style
$check-copyright
$end
```

明示的に `$skill-name` と呼ばなくても、SKILL.md の description に合致する作業では Codex がスキルを選択できます。

## セッション管理

SessionStart hook で、現在のプロジェクトに `resources/progress.md` / `resources/todo.md` があれば表示します。

セッション終了前は `$end` を使うことを推奨します。`progress.md` / `todo.md` の更新と、会話トランスクリプトの保存を行います。

## トランスクリプト

Codex はセッションの rollout JSONL を `~/.codex/sessions/` 以下に保存します。以下で、そのプロジェクトのセッションを古い順に Markdown へ変換できます。

```bash
python3 ~/.codex/scripts/export-transcript.py <project_dir> [output_dir]
```

rollout 先頭の `session_meta` が持つ `cwd` で対象プロジェクトを絞り、`session_id` の先頭 8 桁をファイル名に使います（`YYYY-MM-DD_セッションID.md`）。1 通目のユーザーメッセージに Codex が合成して入れる AGENTS.md と環境情報は出力しません。ツール呼び出しは `*[exec を実行]*` の 1 行だけ残し、実行結果は省略します。

dot-claude 版の `export-transcript.py` と同じ出力形式に揃えてありますが、rollout JSONL の形式は今後変わりうるので、実データを見ながら調整します。

## 既知の非移植部分

- Claude Code の `statusline.py`: Codex の TUI とは仕組みが異なるため未移植
- Claude Code の `PostToolUse` による文字数表示: Codex の hook payload を実際に確認してから実装する
- Claude Code の permission / sandbox 設定: Codex の設定体系に合わせて別途設計する
- プロジェクト固有の個人メモ: Codex の標準ファイル名ではないため、`AGENTS.local.md` とし、`AGENTS.md` から存在時に読む方式にする

この「未移植」を意図的に残しています。まず実際に Codex で執筆し、差分を見つけてから Codex 固有の実装に寄せます。

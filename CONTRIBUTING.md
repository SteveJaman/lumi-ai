# Contributing to Lumi

Thanks for wanting to help. Lumi is a local AI companion written mostly in Python, with a
plain-JavaScript web app (`web/`), a Tauri desktop island (`island/`) and a static website (`site/`).

## Getting set up

Follow [docs/development.md](docs/development.md). In short:

```powershell
git clone --recurse-submodules https://github.com/SteveJaman/lumi-ai.git
cd lumi-ai
conda create -n lumi python=3.11 -y
conda activate lumi
pip install -r requirements.txt
copy .env.example .env
python main.py
```

You need [Ollama](https://ollama.com) running for the models.

## Before you open a pull request

1. **Branch.** Work on a branch, not `main`. Changes to the agent harness (`modules/harness/`,
   `data/hooks/`, `data/workflows/`, `LUMI.md`) always go through a pull request.
2. **Test.** While you work, run the test file you touched:
   `python -m pytest tests/test_<area>.py -q`. Before you push, run the full suite:
   `python -m pytest tests -q -p no:cacheprovider`. One test,
   `test_agent_tools.py::test_safe_path_rejects_absolute_outside_root`, is known to fail on Windows.
3. **Keep the scope small.** One change per pull request. Don't change the SDK wire protocol (`sdk/`).
4. **Write for the local model.** Every new agent tool has a description under two sentences and
   a JSON schema; the local model reads them to decide when to call it.
5. **Never commit secrets or runtime data.** Everything Lumi writes at runtime lives under `data/`
   and is ignored; check `git status` before you commit.

## Commit messages

Short, in the present tense, saying what changed for the user:
`Web: drag the quick dock's button to move it`. Prefix the area (`Web:`, `RAG:`, `Island:`,
`Harness:`, `Docs:`) when it helps.

## Reporting bugs and asking for features

Use the [issue templates](https://github.com/SteveJaman/lumi-ai/issues/new/choose), or ask first
in [Lumi's Lounge on Discord](https://discord.gg/by3EZ8uAdx). For security
problems, see [SECURITY.md](SECURITY.md) instead: please don't open a public issue.

By contributing you agree that your work is released under the [MIT License](LICENSE) and that you
follow the [Code of Conduct](CODE_OF_CONDUCT.md).

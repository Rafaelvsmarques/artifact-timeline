# AI-assisted development disclosure

ChatGPT/Codex assistance produced this initial synthetic-only timeline prototype during the December 2026 portfolio session. The assistant generated the Python CLI, validation/normalization and deduplication logic, tests, fixture generator, CI and documentation and reviewed the read-only import, timestamp and provenance rules.

Actually validated: Python compilation, example CSV command, and 15 passing unittest cases in Python 3.12.16, including CLI subprocesses and a before/after SHA-256 comparison of the SQLite snapshot. Not validated: remote CI, Windows execution, large-scale performance, independent security/forensic validation, production use or any real evidence.

O proprietário deve reproduzir os resultados, estudar e manter o código antes de alegar domínio independente. Não foram utilizados dados reais ou serviços pagos; não foi criado um histórico artificial de contribuições.

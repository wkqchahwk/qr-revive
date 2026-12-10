# Security Policy

## Supported versions

Security fixes are applied to the latest release on `main`.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through
**GitHub Security Advisories** on this repository. Do not open a public issue
for a vulnerability that could affect users before a fix is available.

Include the version, operating system, the command or API call used, and a
minimal input (or a description of it) that reproduces the problem.

## Threat model

`qr_revive` is a local, offline tool that treats **both the image and the QR
payload as untrusted input**.

| Asset | Risk | Mitigation |
|---|---|---|
| Browser / OS | A QR can contain a phishing or malicious URL | Only `http(s)`; no credentials, control characters, whitespace or backslashes; private/loopback IPs rejected; `--allow-domain` allowlist |
| Terminal | A payload can contain ANSI/OSC escape sequences | Control characters are escaped in human output; zxing uses HRI text mode |
| Host memory/CPU | Decompression bombs or pathological images | 64 MiB file limit, 80 MP pixel limit, downscaled detection, 0-300 s budget |
| Output directory | Crafted input names could escape or collide | Filenames derived from user input are sanitised |
| Sensitive data | `--debug` / `--clean-out` persist images and payloads | Documented; outputs are not uploaded anywhere |
| Dependency chain | Malicious or breaking upstream releases | Upper version bounds; CI installs from source |

## Repository hygiene

`.env`, local keys, logs, databases, personal photos or payloads, plans and
machine-specific paths must never be tracked. Use the git-ignored `private/`
directory for local material, and keep the tracked `.env.example` free of real
values. `scripts/check_repo_hygiene.py` runs in pre-commit and CI and rejects
common token patterns, local user paths and sensitive file names.

If a secret is committed, rotate it first, then purge it from history; deleting
the file in a later commit is not sufficient.

## Out of scope

- The correctness of the URL itself. Reed-Solomon verifies the QR symbol, not
  the destination.
- Compromise of the host through a separate vulnerability in OpenCV, Pillow or
  the operating system image decoders. Run untrusted files in a sandbox or VM.
- Physical access to the machine or its clipboard.

## Hardening recommendations

- For unattended auto-open, create `contrib/windows/allowlist.txt` (one domain
  per launcher run) or pass `--allow-domain`.
- Do not run `--watch --open` on a shared or untrusted directory.
- Keep the output of `--debug` and `--clean-out` out of shared storage.
- Run `pip-audit` and update dependencies regularly.

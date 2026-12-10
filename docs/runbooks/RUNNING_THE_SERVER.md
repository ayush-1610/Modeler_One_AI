# Running the server (administrators)

The steps done on the server, or from the Mac's checkout: start the tool, load the worked examples, the master key, the
in-house model's key, the Claude calibration run, one model for every agent without the console, connecting the
console to Keycloak and the authenticator for everyone. They were in the user guide (`docs/USING_THE_TOOL.md`, the
app's Help page) until 2026-12-10 (audit R08): Help now shows each person what their roles let them do, and only an
administrator its sections on the AI model keys, people and companies, which link here.

## 1. Start the tool on the server (from the Mac)

```bash
cd ~/Modeler_One_AI            # the git checkout on the Mac
git pull origin main
bash deploy/dev/deploy_to_server.sh      # rsync, install, build the web app, restart API + web, print the URL
```

Open `http://<server>:3000` (the LAN address the script prints, or the tailnet address after
`bash ~/Modeler_One_AI/deploy/server/setup_tailscale.sh` on the server, which gives a stable address from anywhere).

## 2. Load every worked example (on the server)

```bash
ssh adt-server 'bash ~/Modeler_One_AI/deploy/server/seed_examples.sh'     # 3 campaigns at a time
ssh adt-server 'tail -f ~/modeler-logs/seed.log'                           # progress
```

It creates one project per example through the API, exactly as you would in the browser (project, CPF, studies,
analysis plan generated and signed, campaign started), and runs the campaigns on PK-Sim a few at a time. Run it again
at any time: examples already in the tool are skipped. It refuses to start with less than 5 GB free.

| Project | What it shows |
|---|---|
| Dapagliflozin (as published) / (refit S1-S3) | The plan-exit drug: 40 real studies (IV microdose, solution, tablets, fed, multiple dose, renal impairment). As published: the peer-reviewed parameters judged stage by stage. Refit: the parameters MS-01 lets S1–S3 fit, freed and fitted on PK-Sim. |
| Rifampicin (as published) / (refit S1-S3) | The second plan-exit drug: saturable AADAC metabolism, OATP1B1 / P-gp transport, auto-induction, 53 studies. |
| Midazolam, Alfentanil, Alprazolam, Clarithromycin, Digoxin, Metformin, Raltegravir, Ketoconazole, Voriconazole, Itraconazole | The other published OSP library models with their clinical data (CYP3A4 / UGT metabolism, transporters, particle dissolution, loading-dose regimens, pH-dependent solubility, fed-state alternatives). |
| Verapamil, Omeprazole, Dabigatran, Itraconazole, Ketoconazole systems | Parent with enantiomers and metabolites simulated together (sum observers, CYP2C19 poor metabolisers, prodrug). The parent is fitted and gated; metabolite data are reported (phase 2 needs the MS-01 amendment). |
| Aciclovir (illustrative) | A hand-made quick check of the software path; labelled as such, not evidence. |

## 3. The server's master key (once)

It seals every key the console stores (Help → AI model keys, step 1).

1. On the server, open `~/.modeler-secrets.env` (copied from `deploy/server/modeler-secrets.env.example`, mode 600).
2. If `MODELER_MASTER_KEY=` is empty, make one: `python3 -c 'import os,base64;print(base64.b64encode(os.urandom(32)).decode())'`.
   Put it after the `=`.
3. Restart the stack: `bash deploy/server/stop_modeler.sh`, then `bash deploy/server/run_modeler.sh`.
4. Keep a copy of this line somewhere safe, outside the server. Changing or losing it makes every stored key
   unreadable: they must then be added again.

## 4. The in-house model's key (the LiteLLM proxy on the server)

This is the key the agents use for Qwen Coder (Help → AI model keys, step 2). It is LiteLLM's own master key, set when LiteLLM was started on the server:
1. Find how LiteLLM runs: `ps -ef | grep -i litellm`. The command shows its config file (`--config ...yaml`), if any.
2. The key is either `general_settings: master_key:` in that config file, or the `LITELLM_MASTER_KEY` variable of
   the process that started it. It usually starts with `sk-`.
3. Put it in `~/.modeler-secrets.env` as `LITELLM_KEY=` (with `LITELLM_BASE=http://127.0.0.1:4000/v1` and
   `MODELER_LLM_MODEL=qwen-coder`), or in the console: Admin → Keys → Add a key → "In-house model (LiteLLM proxy)",
   with the proxy address and the key.
4. Check it: `source ~/.modeler-secrets.env && uv run python -m modeler_agents.llm_check`.

## 5. The Claude calibration run (once)

D2, about $0.70, once; done 2026-11-29: $0.67, 3.9 min, 58 of 60. After the Claude key is active (Help → AI model
keys, step 4), on the server:
`bash deploy/server/calibrate_dataroom.sh --dry` shows the models, the estimate and this month's spend, with no
call. Then `bash deploy/server/calibrate_dataroom.sh` runs every Data room agent once on the made-up Exampleamide
delivery (the "Claude demo" preset, hard-capped at $5.50; no client file, no project touched). It ends with a
**COST** line (by agent) and an **ACCURACY** line (how many of the delivery's 60 values it got right; Nemotron
Ultra, free, 2026-11-24: 58), then what the room holds. Send those lines to the team before any other Claude spend.
Leave the agents on their current models until then. `calibrate_dataroom.sh --show <run folder>` scores a
finished run again with the current code, with no model call. The presets' estimates and the Data room's
estimate before a paid run are measured on this run (CHANGELOG 2026-11-29).

## 6. One model for every agent, without the console

From the secrets file on the server: set `MODELER_LLM_PROVIDER=groq` with
`GROQ_API_KEY=`, `MODELER_LLM_PROVIDER=nvidia` with `NVIDIA_API_KEY=`, or `MODELER_LLM_PROVIDER=anthropic` with
`ANTHROPIC_API_KEY=` and `MODELER_LLM_MODEL=claude-sonnet-5-5`, then restart. The console's per-agent
choices, when made, take precedence over the file.

## 7. Connect the console to Keycloak (once, from the Mac)

It runs on the server (`ssh -t` gives it a terminal for the
password prompt); run on the Mac itself, it stops and says so.
```bash
ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh connect'
```
Keycloak asks for its administrator's password in the terminal (it never reaches the app). The command sets up the
console's service account, makes it a new secret and stores it as the console's active key. Run it again any time to
rotate that secret.

## 8. The authenticator for everyone

For now it is off for everyone but administrators: until the owner's end-to-end test, only
platform administrators give the 6-digit code; everyone else signs in and signs with their password alone, and new
people are not asked to set up the app. Turn it back on for everyone from the Mac:
```bash
ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh authenticator on'
```
(`authenticator off` turns it off again.) The People page says which holds.

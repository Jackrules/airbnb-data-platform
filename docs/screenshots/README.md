# Screenshots

| File | What it shows | Where captured |
|---|---|---|
| `dashboard.png` | Market dashboard (Aibar's page) on the full RDS warehouse: 29,918 listings, $182 median listing price, 51.8% calendar availability, 4.73 average rating | AWS deployment, 2026-12-04 |
| `chatbot_noise_brooklyn.png` | Review chatbot, borough = Brooklyn, "What are frequent complaints about noise?": 8 cited Brooklyn reviews with links and similarity scores | AWS deployment, 2026-12-04 |
| `chatbot_subway_queens_private_room.png` | Review chatbot, borough = Queens, room type = Private room, "Is it easy to get to Manhattan by subway?": all 8 sources are Queens private rooms | AWS deployment, 2026-12-04 |
| `chatbot_answers.txt` | The text of both chatbot responses and their sources, as shown in the screenshots | AWS deployment, 2026-12-04 |
| `housing_map_local.png`, `housing_city_comparison_local.png` | Housing market page (Zillow) | Local run of the same code and data, 2026-12-04 (the AWS capture of this page was taken before the map finished drawing) |

The chatbot screenshots show **retrieval-only mode**: no valid LLM API key was configured at capture
time, and the page says so under the banner ("Answer mode: retrieval only"). Retrieval, filtering and
citations are the real output of the deployed system; no generated answer is shown or implied.

All captures come from `deploy/capture_screenshots.py` (headless Chromium, 1440 px wide). To
recapture after adding an API key, run it on the server:
`/opt/shots-venv/bin/python deploy/capture_screenshots.py --url http://localhost:8501 --out docs/screenshots`.

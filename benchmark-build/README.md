# Team benchmark build

The archived E2 and E7 measurements use commit `6ce6320f4402da5a2f8edd2c1d54c1fe81e37708`. This directory includes its exam server, ordinary client and unit tests. `verified-source.json` identifies each upstream Git blob. The project root contains the primary submission implementation and its experiments.

From this directory, run `python -m unittest discover -s tests -v`. The threaded and asyncio entry points are `server_threaded.py` and `server_async.py`. Use `python server_threaded.py --help` for server options.

The Docker setup adapts the team's original topology for ordinary exam traffic. It provides server, campus, broadband and mobile containers on an internal network. Run `docker compose -f labnet/docker-compose.yml config` to inspect the resolved settings. On a Docker host, use `docker compose -f labnet/docker-compose.yml up -d --build`, then `docker compose -f labnet/docker-compose.yml exec server python server_threaded.py --help`. When finished, use `docker compose -f labnet/docker-compose.yml down`. Image building requires package downloads. The submission's reported measurements come from the identified campaigns.

[Team repository snapshot](https://github.com/hamza-shd-dev/online-exam-server/tree/6ce6320f4402da5a2f8edd2c1d54c1fe81e37708)

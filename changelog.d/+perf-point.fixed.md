A client of `ingots.perf` raising `TimeoutError` fails the load: it ended it
before its time in silence. Clients printing a lot no longer hang `perf point`.

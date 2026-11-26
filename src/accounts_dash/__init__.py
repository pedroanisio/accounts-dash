"""accounts-dash: see which identity owns which service account, and open it
in the matching Chrome profile.

Standard library only. The server binds to 127.0.0.1 and can only launch
accounts that are in the registry, in profiles Chrome itself reports.

The code is in layers, and each layer imports only from the ones listed before it:

  domain/     what an account, group, tag and service are, and the rules they obey
  ports.py    what the use cases need from the outside world, as small interfaces
  usecases/   what the tool does, written against those interfaces
  adapters/   the registry file, Chrome and its databases, behind those interfaces
  server/     the dashboard's HTTP server: transport, a route table, thin handlers
  app.py      the one place that builds the adapters and hands them to the rest
  cli.py      the command line
"""

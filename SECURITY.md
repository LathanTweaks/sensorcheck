# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please report security problems privately through GitHub:
**Security → Report a vulnerability** on this repository
(private vulnerability reporting). Do not open a public issue.

You should get a first reply within 7 days. Once a fix is released, the report
is credited in the changelog unless you ask otherwise.

## What counts as a security bug

SensorCheck reads files that people download from forums and chats, so these
are treated as security bugs:

- crashes or hangs caused by a crafted log (files over 200 MB are refused),
- anything that makes SensorCheck run, import or fetch part of a log,
- output that lets a crafted log inject content into a terminal, Markdown
  page or JSON consumer beyond its own text.

## Design

- SensorCheck reads the files it is given as text and writes only to standard
  output. It has no network access and no runtime dependencies.

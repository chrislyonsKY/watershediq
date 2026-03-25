# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.x (current) | ✅ |

## Reporting a Vulnerability

**Do not report security vulnerabilities through public GitHub Issues.**

To report a vulnerability:

1. Email **chrislyonsKY** via GitHub profile contact with the subject line:
   `[Security] WatershedIQ — brief description`
2. Include:
   - A description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Any suggested mitigations (optional)

You will receive an acknowledgment within **72 hours**. We aim to triage and respond
with a timeline within **7 days**.

## Disclosure Policy

We follow [responsible disclosure](https://en.wikipedia.org/wiki/Coordinated_vulnerability_disclosure).
Please allow us reasonable time to patch before public disclosure.

## Scope

The following are **in scope**:
- Vulnerabilities in project source code
- Container security issues (exposed ports, privilege escalation)
- Dependency vulnerabilities introduced by this project's configuration
- BYOK API key handling (browser session management)

The following are **out of scope**:
- Vulnerabilities in upstream dependencies (report directly to the upstream maintainer)
- Issues in third-party APIs (USGS, EPA, NLDI)
- Issues in development/test tooling not shipped with the project

## Security Updates

Security fixes are documented in [CHANGELOG.md](CHANGELOG.md) under the `### Security`
heading.

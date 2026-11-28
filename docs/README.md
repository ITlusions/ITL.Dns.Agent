# Documentation index

Numbered by topic, folders as `N-topic/`, files as `N.M-title.md` (the convention
[`ITL.CertManager.CA`](https://github.com/ITlusions/ITL.CertManager.CA) and
[`ITL.Bind.Config`](https://github.com/ITlusions/ITL.Bind.Config) already use).

- [1-overview](1-overview)
  - [1.1 Purpose](1-overview/1.1-purpose.md)
  - [1.2 Architecture](1-overview/1.2-architecture.md)
- [2-authentication](2-authentication)
  - [2.1 Authentication strategies](2-authentication/2.1-auth-strategies.md)
  - [2.2 mTLS (not usable yet)](2-authentication/2.2-mtls.md)
  - [2.3 ServiceAccount token (confirmed working)](2-authentication/2.3-service-account-token.md)
- [3-authorization](3-authorization)
  - [3.1 RBAC design](3-authorization/3.1-rbac-design.md)
  - [3.2 Provisioning chart](3-authorization/3.2-provisioning-chart.md)
- [4-credential-storage](4-credential-storage)
  - [4.1 systemd-creds](4-credential-storage/4.1-systemd-creds.md)
  - [4.2 Provisioning script](4-credential-storage/4.2-provisioning-script.md)
- [5-operations](5-operations)
  - [5.1 Live test results](5-operations/5.1-live-test-results.md)
  - [5.2 Open points](5-operations/5.2-open-points.md)
  - [5.3 Periodic runs](5-operations/5.3-periodic-runs.md)
- [6-onboarding](6-onboarding)
  - [6.1 Onboarding flow](6-onboarding/6.1-onboarding-flow.md)
  - [6.2 itlc findings](6-onboarding/6.2-itlc-findings.md)
- [7-target-architecture](7-target-architecture)
  - [7.1 Broker API (goal, not yet built)](7-target-architecture/7.1-broker-api.md)
  - [7.2 Broker + independent admission webhook (alternative goal, not yet built)](7-target-architecture/7.2-signed-admission.md)
  - [7.3 ValidatingAdmissionPolicy (preferred goal, not yet built)](7-target-architecture/7.3-validating-admission-policy.md)

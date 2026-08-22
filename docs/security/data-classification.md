# Data classification

| Class | Examples | Handling baseline |
| --- | --- | --- |
| Public | published listing description, public resource attributes | integrity controls, cacheable where appropriate |
| Internal | operational metrics, non-sensitive configuration, moderation workflow metadata | authenticated staff/service access |
| Confidential | private profiles, booking metadata, exact non-public trip details, private messages | least privilege, encryption, retention limits, no default log bodies |
| Highly sensitive | auth tokens, government-ID evidence, payout/bank references, security evidence | strict minimization, isolated access, never log, provider/reference storage preferred |
| Prohibited | raw card PAN/CVV, plaintext passwords, production private keys committed to repo | must not be collected/stored by NomadGrid in ordinary application storage |

Classification is refined per field when concrete domain schemas are introduced.

SentinelFlow Documentation
==========================

**SentinelFlow** is a SOC alert triage automation framework that integrates
Splunk Enterprise Security, CrowdStrike Falcon, and the MITRE ATT&CK framework
to reduce alert triage time from 45 minutes to under 5 minutes per incident.

Architecture Overview
---------------------

.. code-block:: text

   ┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐
   │ Splunk ES    │────▶│  SentinelFlow    │────▶│  ServiceNow     │
   │ REST API     │     │  Pipeline        │     │  Security Ops   │
   └─────────────┘     │                  │     └─────────────────┘
                        │  1. Ingest       │
   ┌─────────────┐     │  2. Enrich       │     ┌─────────────────┐
   │ CrowdStrike  │────▶│  3. Correlate    │────▶│  Audit Logs     │
   │ Falcon API   │     │  4. Classify     │     │  (JSON)         │
   └─────────────┘     │  5. Report       │     └─────────────────┘
                        │                  │
   ┌─────────────┐     │  ML Engine:      │
   │ MITRE ATT&CK │────▶│  TF-IDF + RF    │
   │ Framework    │     └──────────────────┘
   └─────────────┘

Modules
-------

.. toctree::
   :maxdepth: 2

   modules

.. automodule:: sentinelflow.config
   :members:

.. automodule:: sentinelflow.models
   :members:

.. automodule:: sentinelflow.splunk_client
   :members:

.. automodule:: sentinelflow.crowdstrike_client
   :members:

.. automodule:: sentinelflow.mitre_attack
   :members:

.. automodule:: sentinelflow.classifier
   :members:

.. automodule:: sentinelflow.servicenow
   :members:

.. automodule:: sentinelflow.pipeline
   :members:

.. automodule:: sentinelflow.resilience
   :members:

.. automodule:: sentinelflow.logging_config
   :members:

Indices
-------

* :ref:`genindex`
* :ref:`modindex`

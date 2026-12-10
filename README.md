# logging_decorator_azure

A decorator that logs each function call (with its arguments) and any exceptions to Azure Application Insights.

## Setup

```bash
pip install -r requirements.txt
export APPLICATIONINSIGHTS_CONNECTION_STRING="InstrumentationKey=...;IngestionEndpoint=..."
# or, legacy: export APPINSIGHT_KEY="<instrumentation key>"
```

## Usage

```python
from logger import log_decorator

@log_decorator.send_logs()
def add(a, b):
    return a + b
```

Exceptions are logged and re-raised. Azure is configured on first use, not at import.

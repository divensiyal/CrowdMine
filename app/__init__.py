# Load variables from a local .env file (if present) before any module reads
# configuration, so os.getenv-based settings (CORS_ORIGINS, DATASET_DIR)
# behave the same as the pydantic settings. Existing environment variables
# always win over values in .env.
from dotenv import load_dotenv

load_dotenv()

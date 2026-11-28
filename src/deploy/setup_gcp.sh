#!/usr/bin/env bash
# Fase 0: preparación del proyecto dedicado de GCP y alertas de presupuesto.
# Plantilla hasta confirmar APIs y cuotas en T-0.
# Por defecto corre en --dry-run; pasa --execute para aplicar cambios en GCP.

set -euo pipefail

DRY_RUN=1
BUDGET_USD="${GLOBAL_BUDGET_USD:-5.00}"
LOCATION="${GOOGLE_CLOUD_LOCATION:-us-central1}"

usage() {
  cat <<'EOF'
Uso:
  GOOGLE_CLOUD_PROJECT=<proyecto> BILLING_ACCOUNT_ID=<cuenta> ./deploy/setup_gcp.sh [--dry-run | --execute]

Opciones:
  --dry-run   Muestra los comandos sin ejecutar nada en GCP (por defecto).
  --execute   Ejecuta los comandos de habilitación de APIs y creación de presupuesto.
  -h, --help  Muestra esta ayuda.

Notas de seguridad:
  - Nunca guardes BILLING_ACCOUNT_ID ni credenciales en archivos versionados.
  - Los spend caps por servicio se configuran manualmente en la consola de Facturación.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --execute) DRY_RUN=0 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Opción desconocida: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "${GOOGLE_CLOUD_PROJECT:-}" ]]; then
  echo "Error: define GOOGLE_CLOUD_PROJECT antes de ejecutar este script." >&2
  exit 2
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "Error: gcloud no está instalado o no está en PATH." >&2
  exit 2
fi

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] '
    printf '%q ' "$@"
    printf '\n'
  else
    "$@"
  fi
}

# APIs base (plantilla; T-0 confirma el conjunto exacto en docs/t0-results.md)
APIS=(
  aiplatform.googleapis.com
  agentregistry.googleapis.com
  billingbudgets.googleapis.com
  run.googleapis.com
  cloudbuild.googleapis.com
  artifactregistry.googleapis.com
  networkservices.googleapis.com
  networksecurity.googleapis.com
  iap.googleapis.com
  iam.googleapis.com
  cloudtrace.googleapis.com
  telemetry.googleapis.com
)

echo "=== Fase 0: configuración GCP para proyecto '${GOOGLE_CLOUD_PROJECT}' (${LOCATION}) ==="
run_cmd gcloud services enable "${APIS[@]}" \
  --project="${GOOGLE_CLOUD_PROJECT}" \
  --quiet

if [[ -n "${BILLING_ACCOUNT_ID:-}" ]]; then
  run_cmd gcloud billing budgets create \
    --billing-account="${BILLING_ACCOUNT_ID}" \
    --display-name="devfest-2026-agentops-cap" \
    --budget-amount="${BUDGET_USD}USD" \
    --filter-projects="projects/${GOOGLE_CLOUD_PROJECT}" \
    --threshold-rule=percent=0.50 \
    --threshold-rule=percent=0.80 \
    --threshold-rule=percent=1.00 \
    --quiet
else
  echo "[aviso] BILLING_ACCOUNT_ID no definido: se omite la creación de la alerta de presupuesto."
  echo "        Ejecuta con BILLING_ACCOUNT_ID=<id> para crear la alerta de USD ${BUDGET_USD}."
fi

cat <<EOF

=== Pasos manuales obligatorios en la consola antes de T-0 ===
1. Spend caps (Consola -> Facturación -> Presupuestos y alertas):
   Crea un spend cap por servicio elegible (Agent Platform, Gemini API, Cloud Run)
   cuya suma total quede por debajo de USD ${BUDGET_USD}. No son instantáneos y se
   levantan manualmente (hasta 1 hora). Registra los montos en docs/t0-results.md.
2. Política de organización (IAM):
   Confirma que constraints/iam.managed.disableAccessPolicyBindings esté apagada.
3. Cuotas (IAM y administración -> Cuotas y límites del sistema):
   Verifica si el modelo elegido (${MODEL_NAME:-gemini-3.5-flash-lite}) tiene una
   cuota editable por proyecto en ${LOCATION}.
4. Autenticación local (sin llaves JSON):
   gcloud auth application-default login
EOF

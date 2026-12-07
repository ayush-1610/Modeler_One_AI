// Minutes the Data-room flow waits for its campaign: 8 unless E2E_CAMPAIGN_WAIT_MIN is a positive number (see
// playwright.config.ts). Empty or non-numeric values fall back to 8.
const requested = Number(process.env.E2E_CAMPAIGN_WAIT_MIN);
export const CAMPAIGN_WAIT_MIN = Number.isFinite(requested) && requested > 0 ? requested : 8;

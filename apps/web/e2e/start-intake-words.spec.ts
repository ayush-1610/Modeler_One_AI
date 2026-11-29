// Why the intake agent stopped, said in plain words on Start (the owner, 2026-11-22: "read the proposal" stopped with no
// word why). A pure check of `intakeStopped`: no page, no API.
import { expect, test } from "@playwright/test";
import { intakeStopped } from "../lib/start";

test("each way the intake agent stops is said in plain words, never with a setting's name", () => {
  const cases: [string, string, RegExp][] = [
    ["INCOMPLETE", "stopped after 80 turns", /used all its turns/],
    ["INCOMPLETE", "stopped: it repeated the same calls with the same answers 5 turns in a row", /kept repeating/],
    ["LLM_UNAVAILABLE", "the agent's instructions and material do not fit the model's context window (4096 tokens) even with "
      + "its earlier turns left out; raise it on the server (Ollama: start it with OLLAMA_CONTEXT_LENGTH=32768 …)", /context window/],
    ["LLM_UNAVAILABLE", "the request is longer than the model takes (HTTP 413: Request too large …)", /longer than the AI model/],
    ["LLM_UNAVAILABLE", "the provider's daily limit is reached: Rate limit reached … tokens per day (TPD)", /daily allowance/],
    ["LLM_UNAVAILABLE", "groq rejected the key (HTTP 401: invalid); check GROQ_API_KEY", /Admin → Keys/],
    ["LLM_UNAVAILABLE", "litellm unavailable after 5 attempts: timed out", /could not be reached/],
    ["FAILED", "something else", /stopped with an error/],
  ];
  for (const [status, error, words] of cases) {
    const said = intakeStopped(status, error);
    expect(said).toMatch(words);
    expect(said).not.toMatch(/OLLAMA|GROQ|MODELER_|HTTP|litellm/);
  }
});

// Plan 2026-11-28-one-journey P21 (the audit's LLM-03): the run's record keeps the failure's kind, and Start says what to
// fix from it. The Claude API's "refused the key (401)" and Bedrock's "refused the credentials (403)" matched none of the
// words before, and read "the AI model stopped with an error".
test("the failure's kind says what to fix, whatever the error's words, and the page is Admin → Models", () => {
  const cases: [string, string, string, RegExp][] = [
    ["LLM_UNAVAILABLE", "The Claude API refused the key (401): check the key in the admin console (Keys)", "key", /Admin → Keys/],
    ["LLM_UNAVAILABLE", "Amazon Bedrock refused the credentials (403): check the key", "key", /refused the key.*Admin → Keys/],
    ["LLM_UNAVAILABLE", "The Claude API does not serve the model 'claude-sonnet-5-55': model: claude-sonnet-5-55", "model",
      /does not serve the model.*Admin → Models/],
    ["LLM_UNAVAILABLE", "The Claude API refused the request (400): fallbacks not allowed", "request",
      /refused the request.*Admin → Models/],
    ["LLM_UNAVAILABLE", "groq: Rate limit reached … tokens per day (TPD)", "daily", /daily allowance.*Admin → Models/],
    ["LLM_UNAVAILABLE", "the agent's instructions and material do not fit", "context", /context window.*Admin → Models/],
    ["LLM_UNAVAILABLE", "no answer within 600 s", "timeout", /could not be reached/],
    ["LLM_UNAVAILABLE", "nvidia answered HTTP 502", "server", /could not be reached/],
    ["LLM_UNAVAILABLE", "Amazon Bedrock could not be reached: connection refused", "connect", /could not be reached/],
  ];
  for (const [status, error, failure, words] of cases) {
    const said = intakeStopped(status, error, failure);
    expect(said).toMatch(words);
    expect(said).not.toMatch(/OLLAMA|GROQ|MODELER_|HTTP|litellm|Admin → Agents/);
  }
  // a record written before the kind was kept: the words still say it, the Claude API's 401 and Bedrock's 403 included
  expect(intakeStopped("LLM_UNAVAILABLE", "The Claude API refused the key (401): check the key")).toMatch(/Admin → Keys/);
  expect(intakeStopped("LLM_UNAVAILABLE", "Amazon Bedrock refused the credentials (403)", "")).toMatch(/Admin → Keys/);
});

// The review of P21: a Console workspace's spend limit (a 400) read "check the model in Admin → Models", and a refusal or
// any error of no known kind (stored as "server") read "could not be reached; read the proposal again later".
test("a spent account says the limit, a refusal says it will be declined again, and only a 5xx says read again later", () => {
  const limit = "The Claude API refused the request (400): You have reached your specified workspace API usage limits";
  expect(intakeStopped("LLM_UNAVAILABLE", limit, "quota")).toMatch(/spend limit or has no credit left/);
  expect(intakeStopped("LLM_UNAVAILABLE", limit, "quota")).not.toMatch(/check the model/);
  // a record written before the kind was kept: the words say it
  expect(intakeStopped("LLM_UNAVAILABLE", "Your credit balance is too low to access the Anthropic API")).toMatch(/no credit left/);
  const declined = "Claude declined the request (cyber): no explanation given";
  for (const failure of ["refusal", ""]) {
    const said = intakeStopped("LLM_UNAVAILABLE", declined, failure);
    expect(said).toMatch(/declined to read the proposal.*Admin → Models/);
    expect(said).not.toMatch(/could not be reached|again later/);
  }
  // "server" is the kind of an error no client named: read again later only for the provider's own server error
  expect(intakeStopped("LLM_UNAVAILABLE", "the answer is not JSON", "server")).toMatch(/stopped with an error/);
  expect(intakeStopped("LLM_UNAVAILABLE", "nvidia unavailable: HTTP 503", "server")).toMatch(/could not be reached/);
});

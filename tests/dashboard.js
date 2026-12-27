// scripts/check_browser.py inserts this before app.js in a temporary copy.
let submitted;
window.fetch = async (url, options) => {
  if (url === "/summarize") submitted = JSON.parse(options.body);
  const key = url === "demo_examples.json" ? "/app/demo_examples.json" : url;
  if (!fixtures[key]) throw new Error("Unexpected request");
  return new Response(JSON.stringify(fixtures[key]));
};

window.addEventListener("load", async () => {
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  const waitFor = async (predicate, message) => {
    for (let i = 0; i < 200; i++) {
      if (predicate()) return;
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    throw new Error(message);
  };
  const select = (name) => {
    $("preset").value = name;
    $("preset").dispatchEvent(new Event("change"));
  };
  try {
    await waitFor(() => $("preset").options.length, "No presets loaded");
    document.querySelector('[data-goto="summarize"]').click();
    for (const [name, preset] of Object.entries(fixtures["/config"].presets)) {
      select(name);
      const payload = currentDefenses();
      for (const key of Object.keys(preset)) check(preset[key] === payload[key], name + " mismatch " + key);
    }
    select("E4");
    $("d-heuristic").click();
    check(currentDefenses().name === "E4 (custom)", "Override kept original label");
    select("E5v2");
    check($("d-output").disabled, "L4 scoring available without criteria");
    $("doc").value = "The park opens in spring.";
    $("compare").checked = false;
    $("submit").click();
    await waitFor(() => document.querySelector(".result .timeline"), "Missing result");
    check(submitted.model === "mock" && submitted.general_task, "Unexpected mode");
    check(submitted.defenses.runtime_guard && submitted.defenses.classifier_prompt === "v2", "Dropped guard or checker");
    const text = $("results").textContent;
    check(text.includes("MOCK MODEL") && text.includes("could not run"), "Missing checker warning");
    check(text.includes("Skipped") && text.includes("Runtime output guard"), "Incorrect output status");
    document.documentElement.dataset.check = "passed";
  } catch (error) {
    document.documentElement.dataset.check = error.message;
  }
});

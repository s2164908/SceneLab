Propose candidate assets for this request. For each candidate give:

- the URL of the page or repository where it can be downloaded;
- its source (`polyhaven`, `kenney`, `github`, `openupm` or `other`);
- its licence as an SPDX identifier;
- whether the licence allows redistribution (`allowed`, `forbidden` or `unknown`);
- whether the licence restricts use as input to AI or machine-learning systems (`restricted`,
  `unrestricted` or `unknown`);
- its dimensions in metres and its triangle count, where known;
- why it fits the request.

Give only candidates you can cite this way. Use `unknown`, or null where the schema allows it, for anything
you cannot state. If no candidate meets the request, abstain with `INSUFFICIENT_EVIDENCE` and give no
drafts. Never propose an asset from the Unity Asset Store; you may add search strings for a person to try
there by hand. Leave `citations` empty.

Reply with one JSON object that matches the schema given at the end, and nothing else.

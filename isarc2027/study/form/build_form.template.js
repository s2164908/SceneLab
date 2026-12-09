/**
 * Scene rating study: builds the three versions of the rating form (one Google Form each,
 * each with its own response spreadsheet).
 *
 * GENERATED FILE: study/build_items.py writes build_form.gs from build_form.template.js.
 * Edit the template and re-run the builder instead of editing build_form.gs by hand.
 *
 * Usage (see HOWTO.md): upload the 33 images to one Drive folder, paste the folder id
 * below, run buildForm1 only and check that form on a laptop or desktop computer; then run
 * buildForm2 and buildForm3. Each run logs the link for raters and the spreadsheet link.
 */

// Paste the id of the Drive folder that holds the 33 images (the part of the folder URL
// after "folders/").
const FOLDER_ID = 'PASTE_FOLDER_ID_HERE';

/*@DATA@*/

function buildForm1() { buildVersion_(1); }
function buildForm2() { buildVersion_(2); }
function buildForm3() { buildVersion_(3); }

function buildForms() {
  for (let v = 1; v <= DATA.versions.length; v++) buildVersion_(v);
}

function buildVersion_(v) {
  const files = findImages_();
  const order = DATA.versions[v - 1];
  const title = DATA.form_titles[v - 1];

  const form = FormApp.create(title);
  // First page: the voluntary-participation note, then the rating guide.
  form.setDescription(DATA.about + '\n\n' + DATA.instructions);
  form.setCollectEmail(false);
  trySetting_(function () { form.setEmailCollectionType(FormApp.EmailCollectionType.DO_NOT_COLLECT); });
  trySetting_(function () { form.setRequireLogin(false); });
  form.setLimitOneResponsePerUser(false);
  form.setProgressBar(true);
  form.setShuffleQuestions(false);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  form.setPublishingSummary(false);
  form.setConfirmationMessage(DATA.confirmation);

  // Background question (first page, under the rating guide).
  form.addMultipleChoiceItem()
    .setTitle(DATA.background.title)
    .setChoiceValues(DATA.background.choices)
    .setRequired(true);

  // Two worked examples: picture, request and the scores an expert would give.
  DATA.examples.forEach(function (ex) {
    form.addPageBreakItem().setTitle(ex.title).setHelpText(ex.intro + '\n\nRequest:\n' + ex.request);
    addImage_(form, files[ex.image]);
    form.addSectionHeaderItem().setTitle(DATA.scores_heading).setHelpText(ex.scores);
  });

  // Practice scene (answers are not used).
  const p = DATA.practice;
  form.addPageBreakItem().setTitle(p.title).setHelpText(p.intro + '\n\nRequest:\n' + p.request);
  addImage_(form, files[p.image]);
  addQuestions_(form, p.titles);

  // The 30 scenes, one page each, in this version's order.
  order.forEach(function (itemId, i) {
    const item = DATA.items[itemId];
    form.addPageBreakItem().setTitle(DATA.sections[i]).setHelpText('Request:\n' + item.request);
    addImage_(form, files[item.image]);
    addQuestions_(form, DATA.titles[i]);
  });

  const sheet = SpreadsheetApp.create(title + ' (responses)');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());
  form.setAcceptingResponses(true);
  publishOrWarn_(form, title);

  Logger.log('Form ' + v + ' link for raters: ' + form.getPublishedUrl());
  Logger.log('Form ' + v + ' editor: ' + form.getEditUrl());
  Logger.log('Form ' + v + ' responses spreadsheet: ' + sheet.getUrl());
  return form;
}

function addQuestions_(form, titles) {
  form.addScaleItem()
    .setTitle(titles.adherence)
    .setHelpText(DATA.help.adherence)
    .setBounds(1, 5)
    .setRequired(true);
  form.addScaleItem()
    .setTitle(titles.visibility)
    .setHelpText(DATA.help.visibility)
    .setBounds(1, 5)
    .setRequired(true);
  form.addMultipleChoiceItem()
    .setTitle(titles.enough)
    .setHelpText(DATA.help.enough)
    .setChoiceValues([DATA.yes, DATA.no])
    .setRequired(true);
  form.addMultipleChoiceItem()
    .setTitle(titles.accept)
    .setHelpText(DATA.help.accept)
    .setChoiceValues([DATA.yes, DATA.no])
    .setRequired(true);
}

function addImage_(form, file) {
  form.addImageItem()
    .setImage(file.getBlob())
    .setAlignment(FormApp.Alignment.CENTER)
    .setWidth(740);
}

// Finds every image the forms need in the Drive folder, before anything is created.
function findImages_() {
  if (!FOLDER_ID || FOLDER_ID === 'PASTE_FOLDER_ID_HERE') {
    throw new Error('Paste the Drive folder id into FOLDER_ID at the top of the script first.');
  }
  const folder = DriveApp.getFolderById(FOLDER_ID);
  const names = DATA.examples.map(function (ex) { return ex.image; })
    .concat([DATA.practice.image])
    .concat(Object.keys(DATA.items).map(function (id) { return DATA.items[id].image; }));
  const files = {};
  const missing = [];
  names.forEach(function (name) {
    const it = folder.getFilesByName(name);
    if (!it.hasNext()) { missing.push(name); return; }
    files[name] = it.next();
    if (it.hasNext()) throw new Error('The folder holds more than one file named ' + name + '.');
  });
  if (missing.length) throw new Error('Not found in the Drive folder: ' + missing.join(', '));
  return files;
}

// Publishes the form for respondents. Never skipped silently: if it cannot be confirmed, the log
// says so loudly and names the form, and you must publish it by hand in the Forms editor.
function publishOrWarn_(form, title) {
  if (typeof form.setPublished !== 'function' && typeof form.isPublished !== 'function') {
    const note = 'NOTE: publishing of "' + title + '" could not be checked by the script (this Apps'
      + ' Script version has no setPublished/isPublished). Check it by opening the raters\' link in'
      + ' a private window.';
    Logger.log(note);
    console.warn(note);
    return;
  }
  try {
    if (typeof form.setPublished === 'function') form.setPublished(true);
    if (typeof form.isPublished === 'function' && !form.isPublished()) {
      throw new Error('isPublished() is still false');
    }
  } catch (e) {
    const msg = '!!! WARNING: "' + title + '" could NOT be published (' + e + '). Open it in the'
      + ' Forms editor and press Publish before sending the link. !!!';
    Logger.log(msg);
    console.warn(msg);
  }
}

// Settings that only some account types or Apps Script versions support.
function trySetting_(fn) {
  try { fn(); } catch (e) { Logger.log('Skipped a setting: ' + e); }
}

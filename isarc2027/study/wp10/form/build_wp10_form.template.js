/**
 * Construction scene review: builds the expert-review form (one Google Form with its own
 * response spreadsheet) in the Google account that runs this script.
 *
 * GENERATED FILE. study/wp10/form/build_wp10_form.py writes it from build_wp10_form.template.js,
 * the questions file and the scene materials. Edit those and run the builder again instead of
 * editing this file by hand.
 *
 * Use (see HOWTO.md): paste the whole file into a new project at script.google.com, select the
 * function buildForm in the function list and press Run, once. Every run creates a new form.
 * The function checkForm reads an existing form back and compares it with the snapshot; it can be
 * run on its own, as often as needed, without building anything.
 */

// For checkForm: leave empty to check the form that buildForm created last (its id is kept in the
// script properties), or paste the id of another form here (the part of the editor link after
// /forms/d/).
const FORM_ID = '';

/*@DATA@*/

const IMAGE_WIDTH = 740;
const LAST_FORM_PROPERTY = 'LAST_FORM_ID';
const PROGRESS_EVERY = 10;
const RUN_LIMIT_S = 360;  // Apps Script stops a run after 6 minutes

// Item types the form is built from, by the name each entry in DATA.items has for it.
const EXPECTED_TYPE = {
  page_break: 'PAGE_BREAK',
  section_header: 'SECTION_HEADER',
  clip_link: 'SECTION_HEADER',
  image: 'IMAGE',
  choice: 'MULTIPLE_CHOICE',
  paragraph: 'PARAGRAPH_TEXT'
};

// ---------- build ----------

function buildForm() {
  const started = Date.now();
  Logger.log('Build: ' + JSON.stringify(DATA.build));
  if (DATA.build.placeholder) {
    warn_('PLACEHOLDER BUILD: the images and the clip links are stand-ins. This form is for'
      + ' testing the layout only. Do not send it to anyone.');
  }
  const files = findImages_();  // stops here, before anything is created, if an image is missing
  Logger.log('Drive images opened after ' + seconds_(started) + ' s.');

  const form = FormApp.create(DATA.form.title);
  rememberForm_(form);
  Logger.log('Form id: ' + form.getId() + ' (checkForm can read this form back on its own).');
  form.setTitle(DATA.form.title);
  form.setDescription(DATA.form.description);
  form.setConfirmationMessage(DATA.form.confirmation);
  applySettings_(form);

  DATA.items.forEach(function (item, i) {
    addItem_(form, item, files);
    if ((i + 1) % PROGRESS_EVERY === 0 || i + 1 === DATA.items.length) {
      Logger.log('Added ' + (i + 1) + ' of ' + DATA.items.length + ' items after '
        + seconds_(started) + ' s.');
    }
  });

  const sheet = SpreadsheetApp.create(DATA.form.title + ' (responses)');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());
  form.setAcceptingResponses(true);
  publishOrWarn_(form, DATA.form.title);
  if (DATA.build.placeholder) {
    DriveApp.getFileById(form.getId())
      .setName(DATA.form.title + ' (PLACEHOLDER TEST BUILD, do not send)');
  }
  Logger.log('Form built after ' + seconds_(started) + ' s.');

  Logger.log('Form editor (keep private): ' + form.getEditUrl());
  Logger.log('Responses spreadsheet (keep private): ' + sheet.getUrl());
  finishCheck_(form, readBack_(form), started);
  return form;
}

// Reads an existing form back and compares it with the snapshot, without building anything.
// Run it again after a timeout in buildForm, or after fixing something by hand in the editor.
function checkForm() {
  const started = Date.now();
  let id = FORM_ID;
  if (!id) {
    try {
      id = PropertiesService.getScriptProperties().getProperty(LAST_FORM_PROPERTY);
    } catch (e) {
      Logger.log('Could not read the script properties: ' + e);
    }
  }
  if (!id) {
    throw new Error('No form to check: paste the form id into FORM_ID at the top of the script.');
  }
  const form = FormApp.openById(id);
  Logger.log('Checking the form "' + form.getTitle() + '" (id ' + id + ').');
  Logger.log('Form editor (keep private): ' + form.getEditUrl());
  finishCheck_(form, readBack_(form), started);
  return form;
}

// Logs the result of a read-back. Problems stop the run before the link for experts is shown.
function finishCheck_(form, report, started) {
  report.notes.forEach(function (n) { Logger.log('NOTE: ' + n); });
  if (report.problems.length) {
    report.problems.forEach(function (p) { warn_('!!! ' + p); });
    throw new Error('The form differs from the snapshot (' + report.problems.length
      + ' problem(s), listed above). Do not send it. Fix the form by hand and run checkForm'
      + ' again, or delete it (editor link in the log) and report the problems.');
  }
  Logger.log('Form link for experts: ' + form.getPublishedUrl());
  const summary = report.itemsChecked + ' items and ' + report.settingsRead + ' of '
    + report.settingsTotal + ' settings';
  if (report.unreadable.length) {
    warn_('NOT FULLY CHECKED: ' + report.unreadable.length + ' setting(s) could not be read back ('
      + report.unreadable.join('; ') + '). Items compared: ' + report.itemsChecked
      + ', no difference. Check these settings by hand in the Forms editor (HOWTO.md, step 5).');
  } else {
    Logger.log('Checked ' + summary + ' against the snapshot: no difference.');
  }
  Logger.log('Elapsed ' + seconds_(started) + ' s of the ' + RUN_LIMIT_S + ' s a run may take.');
}

function megabytes_(bytes) {
  return Math.round(bytes / 1048576 * 10) / 10;
}

function seconds_(started) {
  return Math.round((Date.now() - started) / 100) / 10;
}

function rememberForm_(form) {
  try {
    PropertiesService.getScriptProperties().setProperty(LAST_FORM_PROPERTY, form.getId());
  } catch (e) {
    Logger.log('Could not keep the form id in the script properties: ' + e);
  }
}

// ---------- items ----------

function addItem_(form, item, files) {
  if (item.op === 'page_break') {
    const page = form.addPageBreakItem().setTitle(item.title);
    if (item.help) page.setHelpText(item.help);
  } else if (item.op === 'section_header') {
    const header = form.addSectionHeaderItem().setTitle(item.title);
    if (item.help) header.setHelpText(item.help);
  } else if (item.op === 'clip_link') {
    // Forms has no link text in a plain description: the line is the title, the link under it.
    form.addSectionHeaderItem().setTitle(item.title).setHelpText(item.url);
  } else if (item.op === 'image') {
    try {
      form.addImageItem()
        .setImage(imageBlob_(item, files))
        .setTitle(item.caption)
        .setAlignment(FormApp.Alignment.CENTER)
        .setWidth(IMAGE_WIDTH);
    } catch (e) {
      throw new Error('Could not add the image ' + item.file_name + ' (' + e + ')');
    }
  } else if (item.op === 'choice') {
    const q = form.addMultipleChoiceItem()
      .setTitle(item.title)
      .setChoiceValues(item.options)
      .setRequired(item.required);
    if (item.help) q.setHelpText(item.help);
  } else if (item.op === 'paragraph') {
    const q = form.addParagraphTextItem()
      .setTitle(item.title)
      .setRequired(item.required);
    if (item.help) q.setHelpText(item.help);
  } else {
    throw new Error('Unknown item kind: ' + item.op);
  }
}

function imageBlob_(item, files) {
  if (item.placeholder) {
    return Utilities.newBlob(
      Utilities.base64Decode(DATA.placeholder_png[item.placeholder]), 'image/png', item.file_name);
  }
  return files[item.drive_id].getBlob();
}

// Opens every Drive image before anything is created, so a wrong id or name stops the run early.
function findImages_() {
  const files = {};
  const problems = [];
  let count = 0;
  let totalBytes = 0;
  let largest = 0;
  DATA.items.forEach(function (item) {
    if (item.op !== 'image' || item.placeholder) return;
    try {
      const file = DriveApp.getFileById(item.drive_id);
      if (file.getName() !== item.file_name) {
        problems.push(item.file_name + ': the Drive file with id ' + item.drive_id
          + ' is named ' + file.getName());
      } else if (file.getMimeType() !== 'image/png') {
        problems.push(item.file_name + ': not a PNG image (' + file.getMimeType() + ')');
      } else {
        files[item.drive_id] = file;
        count += 1;
        totalBytes += file.getSize();
        largest = Math.max(largest, file.getSize());
      }
    } catch (e) {
      problems.push(item.file_name + ': cannot open the Drive file with id ' + item.drive_id
        + ' (' + e + ')');
    }
  });
  if (problems.length) {
    throw new Error('Images not usable, nothing was created:\n' + problems.join('\n'));
  }
  if (count) {
    Logger.log('Drive images: ' + count + ' files, ' + megabytes_(totalBytes) + ' MB in total,'
      + ' the largest ' + megabytes_(largest) + ' MB.');
  }
  return files;
}

// ---------- settings ----------

function applySettings_(form) {
  trySetting_('collect email', function () { form.setCollectEmail(false); });
  trySetting_('email collection type', function () {
    form.setEmailCollectionType(FormApp.EmailCollectionType.DO_NOT_COLLECT);
  });
  // In Apps Script this is the "restrict to users of the organisation" switch of a Workspace
  // account; an account that is not a Workspace account may refuse it.
  trySetting_('require login', function () { form.setRequireLogin(false); });
  trySetting_('limit one response', function () { form.setLimitOneResponsePerUser(false); });
  trySetting_('allow response edits', function () { form.setAllowResponseEdits(false); });
  trySetting_('link to respond again', function () { form.setShowLinkToRespondAgain(false); });
  trySetting_('summary charts', function () { form.setPublishingSummary(false); });
  trySetting_('progress bar', function () { form.setProgressBar(true); });
  trySetting_('shuffle questions', function () { form.setShuffleQuestions(false); });
}

// Settings that only some account types or Apps Script versions support; the read-back in
// readBack_ shows whether the setting holds.
function trySetting_(name, fn) {
  try { fn(); } catch (e) { Logger.log('Skipped setting "' + name + '": ' + e); }
}

// Publishes the form for respondents. Never skipped silently: if it cannot be confirmed, the log
// says so loudly and names the form, and you must publish it by hand in the Forms editor.
function publishOrWarn_(form, title) {
  if (typeof form.setPublished !== 'function' && typeof form.isPublished !== 'function') {
    warn_('NOTE: publishing of "' + title + '" could not be checked by the script (this Apps'
      + ' Script version has no setPublished/isPublished). Open the expert link in a private'
      + ' window to see whether it is published.');
    return;
  }
  try {
    if (typeof form.setPublished === 'function') form.setPublished(true);
    if (typeof form.isPublished === 'function' && !form.isPublished()) {
      throw new Error('isPublished() is still false');
    }
  } catch (e) {
    warn_('!!! WARNING: "' + title + '" could NOT be published (' + e + '). Open it in the'
      + ' Forms editor, press Publish, then run checkForm. !!!');
  }
}

// One line in the log, once: console.warn shows as a warning in the execution log, and the
// execution log also lists Logger.log, so the message goes through console.warn only.
function warn_(message) {
  console.warn(message);
}

// ---------- read-back ----------

// Reads the form back and compares it with the snapshot data (item by item, in order, then the
// settings). Returns {problems, notes, itemsChecked, settingsRead, settingsTotal, unreadable}.
function readBack_(form) {
  const report = {
    problems: [], notes: [], itemsChecked: 0, settingsRead: 0, settingsTotal: 0, unreadable: []
  };
  checkItems_(form, report);
  checkSettings_(form, report);
  return report;
}

function checkItems_(form, report) {
  const problems = report.problems;
  const items = form.getItems();
  if (items.length !== DATA.items.length) {
    problems.push('The form has ' + items.length + ' items; the snapshot has ' + DATA.items.length);
  }
  DATA.items.forEach(function (want, i) {
    const got = items[i];
    if (!got) return;
    const where = 'item ' + (i + 1) + ' (' + want.op + ')';
    if (got.getType() !== FormApp.ItemType[EXPECTED_TYPE[want.op]]) {
      problems.push(where + ': wrong item type ' + got.getType());
      return;
    }
    const wantTitle = want.op === 'image' ? want.caption : want.title;
    if (got.getTitle() !== wantTitle) {
      problems.push(where + ': title "' + got.getTitle() + '" is not "' + wantTitle + '"');
    }
    const wantHelp = want.op === 'clip_link' ? want.url : (want.help || '');
    const isQuestion = want.op === 'choice' || want.op === 'paragraph';
    if (want.op !== 'image' && (got.getHelpText() || '') !== wantHelp) {
      if (isQuestion) {
        problems.push(where + ' "' + wantTitle + '": the help line is "' + got.getHelpText()
          + '", not "' + wantHelp + '"');
      } else {
        report.notes.push(where + ': the page text differs from the snapshot data.');
      }
    }
    if (want.op === 'choice') {
      const q = got.asMultipleChoiceItem();
      const values = q.getChoices().map(function (c) { return c.getValue(); });
      if (JSON.stringify(values) !== JSON.stringify(want.options)) {
        problems.push(where + ' "' + wantTitle + '": options are ' + JSON.stringify(values));
      }
      if (q.isRequired() !== want.required) problems.push(where + ': required is wrong');
      if (q.hasOtherOption()) problems.push(where + ': has an Other option');
    } else if (want.op === 'paragraph') {
      if (got.asParagraphTextItem().isRequired() !== want.required) {
        problems.push(where + ': required is wrong');
      }
    }
  });
  report.itemsChecked = items.length === DATA.items.length ? items.length : 0;
}

function checkSettings_(form, report) {
  const wanted = [
    ['collects email', function () { return form.collectsEmail(); }, false],
    ['requires login', function () { return form.requiresLogin(); }, false],
    ['limits one response per user',
      function () { return form.hasLimitOneResponsePerUser(); }, false],
    ['lets respondents edit responses', function () { return form.canEditResponse(); }, false],
    ['shows the respond-again link', function () { return form.hasRespondAgainLink(); }, false],
    ['shows summary charts to respondents',
      function () { return form.isPublishingSummary(); }, false],
    ['shows a progress bar', function () { return form.hasProgressBar(); }, true],
    ['shuffles questions', function () { return form.getShuffleQuestions(); }, false],
    ['accepts responses', function () { return form.isAcceptingResponses(); }, true],
    ['is published', function () { return form.isPublished(); }, true]
  ];
  report.settingsTotal = wanted.length;
  wanted.forEach(function (w) {
    let got;
    try {
      got = w[1]();
    } catch (e) {
      report.unreadable.push('the form ' + w[0] + ': ' + e);
      return;
    }
    report.settingsRead += 1;
    Logger.log('Setting read back: the form ' + w[0] + ': ' + got);
    if (got !== w[2]) {
      report.problems.push('The form ' + w[0] + ' is ' + got + '; it must be ' + w[2]);
    }
  });
  try {
    if (form.getDestinationType() !== FormApp.DestinationType.SPREADSHEET) {
      report.problems.push('The responses are not linked to a spreadsheet');
    } else {
      Logger.log('Responses go to the spreadsheet with id ' + form.getDestinationId());
    }
  } catch (e) {
    report.unreadable.push('the response spreadsheet link: ' + e);
  }
  if (form.getTitle() !== DATA.form.title) report.problems.push('The form title is wrong');
  if (form.getDescription() !== DATA.form.description) {
    report.problems.push('The form description is wrong');
  }
  if (form.getConfirmationMessage() !== DATA.form.confirmation) {
    report.problems.push('The confirmation message is wrong');
  }
}

'use strict';
// Runs a generated build_wp10_form.gs against a small mock of the Apps Script services (FormApp,
// DriveApp, SpreadsheetApp, Utilities, Logger) and prints what was built as JSON.
//
//   node wp10_form_harness.js <script.gs> <config.json> [fn1,fn2,...]
//
// The functions (default buildForm) run one after the other in the same context, so that
// checkForm can follow buildForm; one that throws does not stop the next.
// config.json: {"files": {"<Drive id>": {"name": str, "mime": str}}, "blobBytes": int,
//   "quirks": {...}}
// quirks (all optional): requireLoginThrows, summaryIgnored, noPublishMethods,
//   requiresLoginUnreadable, propertiesThrow, imageRejected (setImage throws),
//   killAfterItems (n: the n-th item added throws "Exceeded maximum execution time"),
//   killFirstGetItems (the first getItems call throws it).
// The mock starts every setting at the opposite of what the form needs, so a setting the script
// forgets to set shows up in the result.  A method the real services do not have is a TypeError.

const fs = require('fs');
const vm = require('vm');

const [gsPath, configPath, fnList] = process.argv.slice(2);
const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));
const quirks = config.quirks || {};
const files = JSON.parse(JSON.stringify(config.files || {}));
const blobBytes = config.blobBytes || 1;
const TIMEOUT = 'Exceeded maximum execution time';
let getItemsCalls = 0;

const logs = [];
const warns = [];
const result = { forms: [], sheets: 0, renamed: [], destination: null };

const ItemType = {};
['PAGE_BREAK', 'SECTION_HEADER', 'IMAGE', 'MULTIPLE_CHOICE', 'PARAGRAPH_TEXT'].forEach(function (n) {
  ItemType[n] = { name: n };
});

function makeItem(kind) {
  const s = {
    type: kind, title: '', help: '', required: false, choices: null,
    image: null, alignment: null, width: null
  };
  const self = {
    _state: s,
    getType: function () { return ItemType[kind]; },
    getTitle: function () { return s.title; },
    getHelpText: function () { return s.help; },
    setTitle: function (t) { s.title = t; return self; },
    setHelpText: function (t) { s.help = t; return self; },
    asMultipleChoiceItem: function () { throw new Error('not a multiple choice item'); },
    asParagraphTextItem: function () { throw new Error('not a paragraph text item'); }
  };
  if (kind === 'MULTIPLE_CHOICE' || kind === 'PARAGRAPH_TEXT') {
    self.setRequired = function (b) { s.required = b; return self; };
    self.isRequired = function () { return s.required; };
  }
  if (kind === 'MULTIPLE_CHOICE') {
    self.setChoiceValues = function (v) {
      if (!Array.isArray(v) || !v.length) throw new Error('bad choices');
      s.choices = v.slice();
      return self;
    };
    self.getChoices = function () {
      return s.choices.map(function (v) { return { getValue: function () { return v; } }; });
    };
    self.hasOtherOption = function () { return false; };
    self.asMultipleChoiceItem = function () { return self; };
  }
  if (kind === 'PARAGRAPH_TEXT') self.asParagraphTextItem = function () { return self; };
  if (kind === 'IMAGE') {
    self.setImage = function (blob) {
      if (quirks.imageRejected) throw new Error('Image is too large');
      if (!blob || typeof blob.getBytes !== 'function') throw new Error('not a blob');
      s.image = { bytes: blob.getBytes().length, type: blob.getContentType(), name: blob.getName() };
      return self;
    };
    self.setAlignment = function (a) { s.alignment = a; return self; };
    self.setWidth = function (w) { s.width = w; return self; };
  }
  return self;
}

function makeForm(name) {
  const items = [];
  const st = {
    title: name, description: '', confirmation: '',
    collectEmail: true, requireLogin: false, limitOne: true, editResponses: true,
    respondAgain: true, summary: true, progress: false, shuffle: true,
    accepting: false, published: false, destination: null
  };
  const id = 'FORMID' + (result.forms.length + 1);
  files[id] = { name: name, mime: 'application/vnd.google-apps.form' };
  const add = function (kind) {
    if (quirks.killAfterItems && items.length + 1 >= quirks.killAfterItems) {
      throw new Error(TIMEOUT);
    }
    const it = makeItem(kind);
    items.push(it);
    return it;
  };
  const form = {
    _items: items, _st: st,
    getId: function () { return id; },
    setTitle: function (t) { st.title = t; return form; },
    getTitle: function () { return st.title; },
    setDescription: function (t) { st.description = t; return form; },
    getDescription: function () { return st.description; },
    setConfirmationMessage: function (t) { st.confirmation = t; return form; },
    getConfirmationMessage: function () { return st.confirmation; },
    setCollectEmail: function (b) { st.collectEmail = b; return form; },
    collectsEmail: function () { return st.collectEmail; },
    setEmailCollectionType: function (t) {
      if (t !== FormApp.EmailCollectionType.DO_NOT_COLLECT) throw new Error('unexpected type');
      st.collectEmail = false;
      return form;
    },
    setRequireLogin: function (b) {
      if (quirks.requireLoginThrows) throw new Error('not available for this account');
      st.requireLogin = b;
      return form;
    },
    requiresLogin: function () {
      if (quirks.requiresLoginUnreadable) throw new Error('not available for this account');
      return st.requireLogin;
    },
    setLimitOneResponsePerUser: function (b) { st.limitOne = b; return form; },
    hasLimitOneResponsePerUser: function () { return st.limitOne; },
    setAllowResponseEdits: function (b) { st.editResponses = b; return form; },
    canEditResponse: function () { return st.editResponses; },
    setShowLinkToRespondAgain: function (b) { st.respondAgain = b; return form; },
    hasRespondAgainLink: function () { return st.respondAgain; },
    setPublishingSummary: function (b) { if (!quirks.summaryIgnored) st.summary = b; return form; },
    isPublishingSummary: function () { return st.summary; },
    setProgressBar: function (b) { st.progress = b; return form; },
    hasProgressBar: function () { return st.progress; },
    setShuffleQuestions: function (b) { st.shuffle = b; return form; },
    getShuffleQuestions: function () { return st.shuffle; },
    setAcceptingResponses: function (b) { st.accepting = b; return form; },
    isAcceptingResponses: function () { return st.accepting; },
    setDestination: function (type, sheetId) {
      if (type !== FormApp.DestinationType.SPREADSHEET) throw new Error('unexpected destination');
      result.destination = sheetId;
      st.destination = sheetId;
      return form;
    },
    getDestinationType: function () {
      return st.destination ? FormApp.DestinationType.SPREADSHEET : null;
    },
    getDestinationId: function () { return st.destination; },
    getItems: function () {
      getItemsCalls += 1;
      if (quirks.killFirstGetItems && getItemsCalls === 1) throw new Error(TIMEOUT);
      return items.slice();
    },
    addPageBreakItem: function () { return add('PAGE_BREAK'); },
    addSectionHeaderItem: function () { return add('SECTION_HEADER'); },
    addImageItem: function () { return add('IMAGE'); },
    addMultipleChoiceItem: function () { return add('MULTIPLE_CHOICE'); },
    addParagraphTextItem: function () { return add('PARAGRAPH_TEXT'); },
    getEditUrl: function () { return 'https://docs.google.com/forms/d/' + id + '/edit'; },
    getPublishedUrl: function () { return 'https://docs.google.com/forms/d/e/' + id + '/viewform'; }
  };
  if (!quirks.noPublishMethods) {
    form.setPublished = function (b) { st.published = b; return form; };
    form.isPublished = function () { return st.published; };
  }
  result.forms.push(form);
  return form;
}

const FormApp = {
  ItemType: ItemType,
  Alignment: { CENTER: { name: 'CENTER' } },
  DestinationType: { SPREADSHEET: { name: 'SPREADSHEET' } },
  EmailCollectionType: { DO_NOT_COLLECT: { name: 'DO_NOT_COLLECT' } },
  create: function (name) {
    if (!name) throw new Error('empty name');
    return makeForm(name);
  },
  openById: function (id) {
    const form = result.forms.find(function (f) { return f.getId() === id; });
    if (!form) throw new Error('No item with the given ID could be found.');
    return form;
  }
};

function makeFile(id) {
  const f = files[id];
  if (!f) throw new Error('No item with the given ID could be found.');
  return {
    getName: function () { return f.name; },
    getMimeType: function () { return f.mime; },
    getSize: function () { return blobBytes; },
    getBlob: function () { return makeBlob(Buffer.alloc(blobBytes, 1), f.mime, f.name); },
    setName: function (n) { result.renamed.push(n); f.name = n; return this; }
  };
}

function makeBlob(bytes, type, name) {
  return {
    getBytes: function () { return bytes; },
    getContentType: function () { return type; },
    getName: function () { return name; }
  };
}

const DriveApp = { getFileById: makeFile };
const SpreadsheetApp = {
  create: function (name) {
    result.sheets += 1;
    const id = 'SHEETID' + result.sheets;
    return {
      getId: function () { return id; },
      getUrl: function () { return 'https://docs.google.com/spreadsheets/d/' + id; }
    };
  }
};
const Utilities = {
  base64Decode: function (s) { return Array.from(Buffer.from(s, 'base64')); },
  newBlob: function (bytes, type, name) { return makeBlob(bytes, type, name); }
};
const store = {};
const PropertiesService = {
  getScriptProperties: function () {
    if (quirks.propertiesThrow) throw new Error('properties are not available');
    return {
      setProperty: function (k, v) { store[k] = v; return this; },
      getProperty: function (k) { return k in store ? store[k] : null; }
    };
  }
};
const Logger = { log: function (m) { logs.push(String(m)); } };
const consoleMock = { warn: function (m) { warns.push(String(m)); }, log: function () {} };

const context = vm.createContext({
  FormApp: FormApp, DriveApp: DriveApp, SpreadsheetApp: SpreadsheetApp, Utilities: Utilities,
  PropertiesService: PropertiesService, Logger: Logger, console: consoleMock
});
const errors = [];
const started = Date.now();
try {
  vm.runInContext(fs.readFileSync(gsPath, 'utf8'), context, { filename: gsPath });
} catch (e) {
  errors.push(String(e && e.message ? e.message : e));
}
if (!errors.length) {
  (fnList || 'buildForm').split(',').forEach(function (fn) {
    try {
      vm.runInContext(fn + '()', context);
      errors.push(null);
    } catch (e) {
      errors.push(String(e && e.message ? e.message : e));
    }
  });
}
const error = errors.find(function (e) { return e !== null; }) || null;

const form = result.forms[0] || null;
process.stdout.write(JSON.stringify({
  error: error,
  errors: errors,
  elapsedMs: Date.now() - started,
  forms: result.forms.length,
  sheets: result.sheets,
  renamed: result.renamed,
  destination: result.destination,
  logs: logs,
  warns: warns,
  settings: form ? form._st : null,
  items: form ? form._items.map(function (i) { return i._state; }) : []
}));

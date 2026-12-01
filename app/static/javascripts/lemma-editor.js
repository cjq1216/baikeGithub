(() => {
  if (!window.Quill) return;

  const form = document.getElementById('lemma-form');
  const source = form.elements.namedItem('content');
  const pane = form.querySelector('.editor-pane');
  const host = pane.querySelector('.lemma-editor');
  const toolbar = pane.querySelector('.lemma-toolbar');
  const quill = new window.Quill(host, {
    theme: 'snow',
    bounds: pane,
    placeholder: source.placeholder,
    formats: ['header', 'bold', 'italic', 'underline', 'list', 'blockquote', 'link', 'code', 'code-block'],
    modules: { toolbar: { container: toolbar } },
  });

  const draft = source.value;
  if (draft) {
    // 普通文本交给文本转换，保留换行；富文本只通过 Quill 的剪贴板转换导入。
    const hasTags = /<\/?[a-z][^>]*>/i.test(draft);
    const hasEntities = /&(?:#[\da-fx]+|[a-z][\da-z]*);/i.test(draft);
    const clipboard = hasTags ? { html: draft } :
      hasEntities ? { html: draft.replace(/\n/g, '<br>') } : { text: draft };
    quill.setContents(quill.clipboard.convert(clipboard));
  }
  quill.history.clear();

  quill.root.setAttribute('role', 'textbox');
  quill.root.setAttribute('aria-multiline', 'true');
  quill.root.setAttribute('aria-required', 'true');
  quill.root.setAttribute('aria-labelledby', 'lemma-content-label');
  quill.root.setAttribute('aria-describedby', 'lemma-content-hint');
  document.getElementById('lemma-content-label').addEventListener('click', (event) => {
    event.preventDefault();
    quill.focus();
  });

  const tooltip = pane.querySelector('.ql-tooltip');
  const url = tooltip.querySelector('input');
  url.setAttribute('aria-label', '链接地址');
  url.dataset.link = '例如 https://example.com';
  for (const action of tooltip.querySelectorAll('.ql-action, .ql-remove')) {
    action.tabIndex = 0;
    action.setAttribute('role', 'button');
    action.setAttribute('aria-label', action.classList.contains('ql-remove') ? '移除链接' : '编辑或保存链接');
    action.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        action.click();
      }
    });
  }

  let changed = false;
  quill.on('text-change', () => { changed = true; });
  form.addEventListener('submit', () => {
    if (changed) source.value = quill.getSemanticHTML();
  });
  source.required = false;
  source.hidden = true;
  pane.hidden = false;
})();

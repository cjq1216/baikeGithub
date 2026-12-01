(() => {
  const root = document.documentElement;
  const storageKey = 'baike-theme';
  const preference = window.matchMedia('(prefers-color-scheme: dark)');
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved === 'light' || saved === 'dark') root.dataset.theme = saved;
  } catch {
    // 浏览器不允许使用本地存储时，仍可在当前页面切换。
  }

  const currentTheme = () => root.dataset.theme || (preference.matches ? 'dark' : 'light');
  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme-toggle');
    const updateLabel = () => {
      const label = currentTheme() === 'dark' ? '切换到浅色主题' : '切换到深色主题';
      toggle.setAttribute('aria-label', label);
      toggle.title = label;
    };
    toggle.addEventListener('click', () => {
      const next = currentTheme() === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next;
      try {
        localStorage.setItem(storageKey, next);
      } catch {
        // 主题已应用，无需存储即可使用。
      }
      updateLabel();
    });
    preference.addEventListener('change', updateLabel);
    updateLabel();
    toggle.hidden = false;
  });

  document.addEventListener('submit', (event) => {
    const prompt = event.target.dataset.confirm;
    if (prompt && !window.confirm(prompt)) event.preventDefault();
  });
})();

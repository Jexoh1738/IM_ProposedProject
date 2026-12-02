document.querySelectorAll('.toggle-password').forEach((button) => {
  button.addEventListener('click', () => {
    const input = button.previousElementSibling;
    const isPassword = input.type === 'password';
    input.type = isPassword ? 'text' : 'password';
    button.textContent = isPassword ? 'Hide' : 'Show';
    button.setAttribute('aria-label', `${isPassword ? 'Hide' : 'Show'} password`);
  });
});

document.querySelectorAll('[data-demo-form]').forEach((form) => {
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const message = form.querySelector('.form-feedback');
    if (!form.checkValidity()) {
      form.reportValidity();
      message.textContent = 'Please complete the highlighted fields.';
      message.classList.add('is-visible');
      return;
    }
    message.textContent = 'You’re all set! Account sign-in will be connected next.';
    message.classList.add('is-visible', 'success');
  });
});

// Phone navigation: the "More" button opens a sheet of extra links.
(() => {
  const toggle = document.querySelector('.mobile-tabs .more-toggle');
  const sheet = document.getElementById('more-sheet');
  const backdrop = document.querySelector('.more-backdrop');
  if (!toggle || !sheet || !backdrop) return;
  const setOpen = (open) => {
    sheet.hidden = !open;
    backdrop.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  };
  toggle.addEventListener('click', () => setOpen(sheet.hidden));
  backdrop.addEventListener('click', () => setOpen(false));
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') setOpen(false); });
  sheet.addEventListener('click', (event) => { if (event.target.closest('a')) setOpen(false); });
})();

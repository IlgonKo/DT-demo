// Readbacks and editable fields have different precision. Never quantize device data on load.
const motionNumbers = (() => {
  const formats = [1, 2, 3].map(digits => new Intl.NumberFormat('en-US', {
    useGrouping: false, minimumFractionDigits: digits, maximumFractionDigits: digits,
  }));
  const format = (digits, value) => formats[digits - 1].format(value).replace(/^-0(?=\.0+$)/, '0');
  const position = value => format(3, value);
  const rate = value => format(2, value);
  const originals = new WeakMap();

  function bind(input, isPosition) {
    const digits = isPosition ? 2 : 1;
    input.step = isPosition ? '0.01' : '0.1';
    input.dataset.digits = digits;
    const hint = isPosition ? '위치는 소수 둘째 자리까지 입력하세요.' : '속도와 가감속도는 소수 첫째 자리까지 입력하세요.';
    input.title = hint;
    const message = document.getElementById('number-hint');
    function describe() {
      const original = originals.get(input);
      const display = isPosition ? position : rate;
      const prior = Number.isFinite(original) && original !== input.valueAsNumber
        ? '기존 값 ' + display(original) + ' · ' : '';
      message.textContent = prior + hint;
    }
    input.addEventListener('focus', describe);
    input.addEventListener('input', () => {
      originals.delete(input);
      input.setCustomValidity(input.validity.stepMismatch ? hint : '');
      describe();
    });
    input.addEventListener('blur', () => {
      // Don't move focus back on blur. The common Stop must remain directly accessible.
      message.textContent = '';
      if (input.validity.valid && Number.isFinite(input.valueAsNumber) && !originals.has(input)) {
        input.value = format(digits, input.valueAsNumber);
      }
    });
  }

  function set(input, value) {
    const valid = Number.isFinite(value);
    input.setCustomValidity('');
    input.value = valid ? format(Number(input.dataset.digits), value) : '';
    // Untouched teaching coordinates, speed defaults and drive parameters retain the source value.
    if (valid) originals.set(input, value);
    else originals.delete(input);
  }

  function read(input) {
    if (!input.validity.valid) return NaN;
    return originals.get(input) ?? input.valueAsNumber;
  }

  function check(container) {
    return [...container.querySelectorAll('input[data-digits]')].every(input => input.reportValidity());
  }

  return {position, rate, bind, set, read, check};
})();

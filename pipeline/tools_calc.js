(function (global) {
  'use strict';

  /* ---------- unit tables ---------- */
  var UNITS = {
    length: [
      ['m', 'Meter', 1], ['km', 'Kilometer', 1000], ['cm', 'Centimeter', 0.01],
      ['mm', 'Millimeter', 0.001], ['mi', 'Mile', 1609.344], ['yd', 'Yard', 0.9144],
      ['ft', 'Foot', 0.3048], ['in', 'Inch', 0.0254]
    ],
    weight: [
      ['kg', 'Kilogram', 1], ['g', 'Gram', 0.001], ['mg', 'Milligram', 0.000001],
      ['lb', 'Pound', 0.45359237], ['oz', 'Ounce', 0.028349523125], ['st', 'Stone', 6.35029318]
    ],
    temp: [['C', 'Celsius'], ['F', 'Fahrenheit'], ['K', 'Kelvin']],
    volume: [
      ['L', 'Liter', 1], ['mL', 'Milliliter', 0.001], ['gal', 'US gallon', 3.785411784],
      ['qt', 'US quart', 0.946352946], ['pt', 'US pint', 0.473176473], ['cup', 'US cup', 0.2365882365],
      ['floz', 'US fl oz', 0.0295735295625], ['tbsp', 'Tablespoon', 0.01478676478125],
      ['tsp', 'Teaspoon', 0.00492892159375]
    ]
  };
  var UNIT_DEFAULTS = { length: ['m', 'ft'], weight: ['kg', 'lb'], temp: ['C', 'F'], volume: ['L', 'gal'] };

  /* ---------- formatting ---------- */
  function money(x) {
    if (!isFinite(x)) return '—';
    var neg = x < 0;
    var s = Math.abs(x).toFixed(2);
    var p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + '$' + p[0] + '.' + p[1];
  }

  function nice(x) {
    if (!isFinite(x)) return '—';
    if (x === 0) return '0';
    var ax = Math.abs(x);
    if (ax >= 1e12 || ax < 1e-6) return x.toExponential(4);
    var neg = x < 0;
    var s = Math.abs(x).toFixed(6).replace(/\.?0+$/, '');
    var p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + p.join('.');
  }

  /* ---------- pure calculations ---------- */
  function calcBMI(kg, m) {
    var v = kg / (m * m);
    var cat = v < 18.5 ? 'Underweight' : v < 25 ? 'Normal weight' : v < 30 ? 'Overweight' : 'Obesity';
    return { value: v, category: cat };
  }

  function calcBMR(sex, kg, cm, age) {
    return 10 * kg + 6.25 * cm - 5 * age + (sex === 'female' ? -161 : 5);
  }

  function calcMortgage(loan, annualRatePct, years) {
    var r = annualRatePct / 100 / 12;
    var n = Math.round(years * 12);
    var monthly = r === 0 ? loan / n : loan * r * Math.pow(1 + r, n) / (Math.pow(1 + r, n) - 1);
    return { monthly: monthly, totalInterest: monthly * n - loan, totalPaid: monthly * n, loan: loan };
  }

  function calcCompound(principal, annualRatePct, years, monthlyContrib) {
    var i = annualRatePct / 100 / 12;
    var n = Math.round(years * 12);
    var fv;
    if (i === 0) {
      fv = principal + monthlyContrib * n;
    } else {
      fv = principal * Math.pow(1 + i, n) + (monthlyContrib > 0 ? monthlyContrib * ((Math.pow(1 + i, n) - 1) / i) : 0);
    }
    var contributed = principal + monthlyContrib * n;
    return { future: fv, contributed: contributed, interest: fv - contributed };
  }

  function convert(category, value, from, to) {
    if (category === 'temp') {
      var c;
      if (from === 'C') c = value;
      else if (from === 'F') c = (value - 32) * 5 / 9;
      else c = value - 273.15;
      if (to === 'C') return c;
      if (to === 'F') return c * 9 / 5 + 32;
      return c + 273.15;
    }
    var list = UNITS[category] || [];
    var ff = 1, tt = 1, found = 0;
    for (var i = 0; i < list.length; i++) {
      if (list[i][0] === from) { ff = list[i][2]; found++; }
      if (list[i][0] === to) { tt = list[i][2]; found++; }
    }
    if (found < 2 || !tt) return NaN;
    return value * ff / tt;
  }

  function parseISO(s) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
    if (!m) return NaN;
    return Date.UTC(+m[1], +m[2] - 1, +m[3]);
  }

  function calcDateDiff(start, end) {
    var a = parseISO(start), b = parseISO(end);
    if (isNaN(a) || isNaN(b)) return null;
    if (b < a) { var t = a; a = b; b = t; }
    var days = Math.round((b - a) / 86400000);
    var weekdays = 0;
    for (var i = 0; i < days; i++) {
      var dow = new Date(a + i * 86400000).getUTCDay();
      if (dow !== 0 && dow !== 6) weekdays++;
    }
    return { days: days, weeks: days / 7, weekdays: weekdays };
  }

  function calcPercent(mode, a, b) {
    if (mode === 'pct') return a / 100 * b;
    if (mode === 'is') return a / b * 100;
    return (b - a) / Math.abs(a) * 100;
  }

  function calcTip(bill, pct, people) {
    var tip = bill * pct / 100;
    var total = bill + tip;
    return { tip: tip, total: total, perPerson: total / people };
  }

  function calcSalesTax(price, ratePct) {
    var tax = price * ratePct / 100;
    return { tax: tax, total: price + tax };
  }

  function calcGPA(rows) {
    var pts = 0, cr = 0;
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (isFinite(r.gp) && isFinite(r.cr) && r.cr > 0) {
        pts += r.gp * r.cr;
        cr += r.cr;
      }
    }
    return cr > 0 ? { gpa: pts / cr, credits: cr } : null;
  }

  function calcSalary(mode, amount, hoursWeek, weeksYear) {
    var annual, hourly;
    if (mode === 'h2a') {
      hourly = amount;
      annual = amount * hoursWeek * weeksYear;
    } else {
      annual = amount;
      hourly = amount / (hoursWeek * weeksYear);
    }
    return { annual: annual, hourly: hourly, monthly: annual / 12, biweekly: annual / 26 };
  }

  function parseTime(s) {
    var m = /^(\d{1,2}):(\d{2})/.exec(s || '');
    if (!m) return NaN;
    var h = +m[1], mi = +m[2];
    if (h > 23 || mi > 59) return NaN;
    return h * 60 + mi;
  }

  function calcHours(start, end, breakMin) {
    var a = parseTime(start), b = parseTime(end);
    if (isNaN(a) || isNaN(b)) return null;
    var d = b - a;
    if (d < 0) d += 1440;
    d -= (breakMin || 0);
    if (d < 0) d = 0;
    return { minutes: d, hours: d / 60 };
  }

  global.SortwaterCalc = {
    UNITS: UNITS, UNIT_DEFAULTS: UNIT_DEFAULTS,
    money: money, nice: nice,
    calcBMI: calcBMI, calcBMR: calcBMR, calcMortgage: calcMortgage, calcCompound: calcCompound,
    convert: convert, calcDateDiff: calcDateDiff, calcPercent: calcPercent, calcTip: calcTip,
    calcSalesTax: calcSalesTax, calcGPA: calcGPA, calcSalary: calcSalary, calcHours: calcHours
  };

  if (typeof document === 'undefined') return;

  /* ---------- DOM wiring ---------- */
  function raw(el, k) {
    var i = el.querySelector('[data-k="' + k + '"]');
    return i ? i.value : '';
  }
  function num(el, k) {
    var v = parseFloat(raw(el, k));
    return isNaN(v) ? NaN : v;
  }
  function numOr(el, k, d) {
    var v = num(el, k);
    return isNaN(v) ? d : v;
  }
  function syncUnits(el) {
    var sel = el.querySelector('[data-k="units"]');
    if (!sel) return null;
    var v = sel.value;
    Array.prototype.forEach.call(el.querySelectorAll('.us, .metric'), function (row) {
      var isUs = row.classList.contains('us');
      row.hidden = v === 'us' ? !isUs : isUs;
    });
    return v;
  }
  function heightWeight(el, us) {
    var ft, inch, lb, cm, kg;
    if (us === 'us') {
      ft = num(el, 'ft');
      if (isNaN(ft)) ft = 0;
      inch = num(el, 'in');
      if (isNaN(inch)) inch = 0;
      lb = num(el, 'lb');
      if (!(ft > 0 || inch > 0) || !(lb > 0)) return null;
      return { kg: lb * 0.45359237, m: (ft * 12 + inch) * 0.0254, cm: (ft * 12 + inch) * 2.54 };
    }
    cm = num(el, 'cm');
    kg = num(el, 'kg');
    if (!(cm > 0) || !(kg > 0)) return null;
    return { kg: kg, m: cm / 100, cm: cm };
  }
  function fillUnits(el) {
    var catSel = el.querySelector('[data-k="cat"]');
    if (!catSel) return;
    var cat = catSel.value;
    if (!UNITS[cat]) return;
    var from = el.querySelector('[data-k="from"]'), to = el.querySelector('[data-k="to"]');
    if (!from || !to) return;
    if (el.dataset.ucat !== cat) {
      var html = UNITS[cat].map(function (u) {
        return '<option value="' + u[0] + '">' + u[1] + ' (' + u[0] + ')</option>';
      }).join('');
      from.innerHTML = html;
      to.innerHTML = html;
      var d = UNIT_DEFAULTS[cat];
      from.value = d[0];
      to.value = d[1];
      el.dataset.ucat = cat;
    }
  }

  var RENDER = {
    bmi: function (el) {
      var hw = heightWeight(el, syncUnits(el));
      if (!hw) return 'Enter your height and weight.';
      var r = calcBMI(hw.kg, hw.m);
      return 'BMI <b>' + r.value.toFixed(1) + '</b> · ' + r.category;
    },
    calories: function (el) {
      var hw = heightWeight(el, syncUnits(el));
      var age = num(el, 'age'), sex = raw(el, 'sex'), act = parseFloat(raw(el, 'act'));
      if (!hw || !(age > 0) || !(act > 0)) return 'Enter age, height and weight.';
      var bmr = calcBMR(sex, hw.kg, hw.cm, age);
      var tdee = bmr * act;
      return 'BMR <b>' + Math.round(bmr) + '</b> cal/day · maintenance <b>' + Math.round(tdee) + '</b> cal/day · lose 500 cal/day → <b>' + Math.round(tdee - 500) + '</b> cal/day.';
    },
    mortgage: function (el) {
      var price = num(el, 'price'), down = numOr(el, 'down', 0), rate = num(el, 'rate'), years = num(el, 'years');
      if (!(price > 0) || !(rate >= 0) || !(years > 0) || down < 0 || down > 100) return 'Enter price, rate, term and down payment %.';
      var loan = price * (1 - down / 100);
      var r = calcMortgage(loan, rate, years);
      return 'Loan <b>' + money(loan) + '</b> · monthly P&amp;I <b>' + money(r.monthly) + '</b> · total interest <b>' + money(r.totalInterest) + '</b>';
    },
    compound: function (el) {
      var p = numOr(el, 'principal', 0), rate = num(el, 'rate'), years = num(el, 'years'), c = numOr(el, 'contrib', 0);
      if (!(rate >= 0) || !(years > 0) || c < 0 || (p === 0 && c === 0)) return 'Enter an amount and a time period.';
      var r = calcCompound(p, rate, years, c);
      return 'Future value <b>' + money(r.future) + '</b> · contributed <b>' + money(r.contributed) + '</b> · growth <b>' + money(r.interest) + '</b>';
    },
    unit: function (el) {
      fillUnits(el);
      var value = num(el, 'val'), cat = raw(el, 'cat'), from = raw(el, 'from'), to = raw(el, 'to');
      if (isNaN(value)) return 'Enter a value.';
      var out = convert(cat, value, from, to);
      if (isNaN(out)) return 'Choose two units.';
      return nice(value) + ' ' + from + ' = <b>' + nice(out) + ' ' + to + '</b>';
    },
    datediff: function (el) {
      var start = raw(el, 'start'), end = raw(el, 'end');
      if (!start || !end) return 'Pick two dates.';
      var r = calcDateDiff(start, end);
      if (!r) return 'Pick two dates.';
      return 'Days <b>' + r.days + '</b> · weeks <b>' + (r.days / 7).toFixed(1) + '</b> · weekdays <b>' + r.weekdays + '</b>';
    },
    percent: function (el) {
      var mode = raw(el, 'mode');
      var labels = { pct: ['Percent (%)', 'Number'], is: ['Part', 'Whole'], change: ['From', 'To'] };
      var la = el.querySelector('[data-k="aLabel"]'), lb = el.querySelector('[data-k="bLabel"]');
      if (la && labels[mode]) la.textContent = labels[mode][0];
      if (lb && labels[mode]) lb.textContent = labels[mode][1];
      var a = num(el, 'a'), b = num(el, 'b');
      if (isNaN(a) || isNaN(b)) return 'Enter two values.';
      if (mode === 'is' && b === 0) return 'The whole cannot be 0.';
      if (mode === 'change' && a === 0) return 'The starting value cannot be 0.';
      if (mode === 'pct') return nice(a) + '% of ' + nice(b) + ' = <b>' + nice(calcPercent(mode, a, b)) + '</b>';
      if (mode === 'is') return nice(a) + ' is <b>' + nice(calcPercent(mode, a, b)) + '%</b> of ' + nice(b);
      var v = calcPercent(mode, a, b);
      return 'From ' + nice(a) + ' to ' + nice(b) + ': <b>' + (v >= 0 ? '+' : '') + nice(v) + '%</b>';
    },
    tip: function (el) {
      var bill = num(el, 'bill'), pct = num(el, 'tip'), people = num(el, 'people');
      if (!(bill >= 0) || !(pct >= 0) || !(people >= 1)) return 'Enter bill, tip and people.';
      var r = calcTip(bill, pct, people);
      return 'Tip <b>' + money(r.tip) + '</b> · total <b>' + money(r.total) + '</b> · per person <b>' + money(r.perPerson) + '</b>';
    },
    salestax: function (el) {
      var price = num(el, 'price'), rate = num(el, 'rate');
      if (!(price >= 0) || !(rate >= 0)) return 'Enter price and tax rate.';
      var r = calcSalesTax(price, rate);
      return 'Tax <b>' + money(r.tax) + '</b> · total <b>' + money(r.total) + '</b>';
    },
    gpa: function (el) {
      var rows = [];
      for (var i = 1; i <= 4; i++) {
        var gp = num(el, 'g' + i), cr = num(el, 'c' + i);
        if (!isNaN(gp) && cr > 0) rows.push({ gp: gp, cr: cr });
      }
      var r = calcGPA(rows);
      if (!r) return 'Pick at least one grade and enter credits.';
      return 'GPA <b>' + r.gpa.toFixed(2) + '</b> · ' + nice(r.credits) + ' credits';
    },
    salary: function (el) {
      var mode = raw(el, 'mode'), amount = num(el, 'amount');
      var hw = numOr(el, 'hweek', 40), wy = numOr(el, 'wyear', 52);
      if (!(amount > 0) || !(hw > 0) || !(wy > 0)) return 'Enter an amount, hours per week and weeks per year.';
      var r = calcSalary(mode, amount, hw, wy);
      if (mode === 'h2a') return 'Annual <b>' + money(r.annual) + '</b> · monthly ' + money(r.monthly) + ' · every 2 weeks ' + money(r.biweekly);
      return 'Hourly <b>' + money(r.hourly) + '</b> · monthly ' + money(r.monthly) + ' · every 2 weeks ' + money(r.biweekly);
    },
    hours: function (el) {
      var r = calcHours(raw(el, 'start'), raw(el, 'end'), numOr(el, 'brk', 0));
      if (!r) return 'Pick start and end times.';
      var h = Math.floor(r.minutes / 60), m = r.minutes % 60;
      var rate = num(el, 'rate');
      var out = 'Duration <b>' + h + 'h ' + (m < 10 ? '0' : '') + m + 'm</b> · decimal <b>' + r.hours.toFixed(2) + '</b> hours';
      if (rate > 0) out += ' · pay <b>' + money(r.hours * rate) + '</b>';
      return out;
    }
  };

  function update(el) {
    var fn = RENDER[el.getAttribute('data-calc')];
    if (!fn) return;
    var out = el.querySelector('[data-out]');
    if (!out) return;
    var html;
    try { html = fn(el); } catch (err) { html = 'Check your inputs.'; }
    out.innerHTML = html;
  }

  Array.prototype.forEach.call(document.querySelectorAll('.calc'), function (el) { update(el); });

  document.addEventListener('input', function (e) {
    var t = e.target;
    var el = t && t.closest ? t.closest('.calc') : null;
    if (el) update(el);
  });
  document.addEventListener('change', function (e) {
    var t = e.target;
    var el = t && t.closest ? t.closest('.calc') : null;
    if (el) update(el);
  });
})(typeof window !== 'undefined' ? window : globalThis);

/* Stay22 (afiliado de alojamientos). Identifica el dispositivo, así que solo se carga si la persona acepta las cookies (vck=ok y versión 2 del aviso).
   Los enlaces de alojamiento ya son enlaces directos de Stay22 y no dependen de este código.
   Ventanas emergentes (Nova) y enlaces automáticos en los textos (Spark) apagados: para encenderlos, quita «nova» o «inline». */
window.s22go = function () {
  try { if (localStorage.getItem('vck') !== 'ok' || localStorage.getItem('vckv') !== '2') return; } catch (e) { return; }
  if (window.Stay22) return;
  (function (s, t, a, y, twenty, two) {
    s.Stay22 = s.Stay22 || {};
    s.Stay22.params = { lmaID: '6b30e11332ce246bbb2c7d1b', nova: { disabledMediums: ['undertab', 'overpop', 'underpop'] }, inline: { excludes: ['vybra.eu'] } };
    twenty = t.createElement(a);
    two = t.getElementsByTagName(a)[0];
    twenty.async = 1;
    twenty.src = y;
    two.parentNode.insertBefore(twenty, two);
  })(window, document, 'script', 'https://lma.stay22.com/letmeallez.js');
};
s22go();

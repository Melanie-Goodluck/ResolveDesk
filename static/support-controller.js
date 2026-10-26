/* Request lifecycle kept separate from rendering so session races can be tested. */
(function (root) {
  'use strict';
  function createSupportController({request, getToken, view}) {
    let generation = 0;
    let busy = false;
    function reset() {
      generation++;
      busy = false;
      view.reset();
      view.pending(false);
      view.error('');
    }
    async function submit(rawQuestion) {
      if (busy) return false;
      const question = rawQuestion.trim();
      const token = getToken();
      if (!token) { view.error('Please sign in before asking a question.'); return false; }
      if (!question || question.length > 2000) {
        view.error('Enter a question of 1–2,000 characters.'); return false;
      }
      const current = generation;
      busy = true;
      view.error('');
      view.pending(true);
      view.append('customer', question);
      try {
        const data = await request(question);
        if (current !== generation || token !== getToken()) return false;
        if (!data || typeof data.answer !== 'string' || !data.answer.trim()) {
          throw new Error('An unexpected response was received. Please try again.');
        }
        view.append('assistant', data.answer);
        view.success();
        return true;
      } catch (error) {
        if (current === generation && token === getToken()) {
          view.error(error.message || 'The request failed. Please try again.');
        }
        return false;
      } finally {
        if (current === generation) {
          busy = false;
          view.pending(false);
        }
      }
    }
    return {submit, reset, isBusy: () => busy};
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {createSupportController};
  else root.ResolveDeskSupport = {createSupportController};
})(typeof globalThis !== 'undefined' ? globalThis : this);

function pick(list, wanted) {
  for (const item of list) {
    if (item === wanted) {
      return item;
    }
  }
  return null;
}

// eslint-disable-next-line no-undef
module.exports = { pick };

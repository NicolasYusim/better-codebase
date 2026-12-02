"use strict";

function createReportTabs(list, panel, labels, activate) {
  const tabs = labels.map((label, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.id = "view-tab-" + index;
    button.textContent = label;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", panel.id);
    button.addEventListener("click", () => {
      if (button.getAttribute("aria-selected") !== "true") activate(index);
    });
    list.append(button);
    return button;
  });

  list.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const current = tabs.indexOf(event.target);
    if (current < 0) return;
    let next;
    switch (event.key) {
      case "Home": next = 0; break;
      case "End": next = tabs.length - 1; break;
      case "ArrowLeft": next = (current + tabs.length - 1) % tabs.length; break;
      case "ArrowRight": next = (current + 1) % tabs.length; break;
      default: return;
    }
    event.preventDefault();
    tabs[next].focus();
    tabs[next].click();
  });

  return {
    select(index) {
      tabs.forEach((tab, i) => {
        tab.setAttribute("aria-selected", String(i === index));
        tab.tabIndex = i === index ? 0 : -1;
      });
      panel.setAttribute("aria-labelledby", tabs[index].id);
    }
  };
}

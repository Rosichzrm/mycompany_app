// Живой поиск по виджетам
function filterWidgets() {
    const searchInput = document.getElementById('widgetSearchInput');
    if (!searchInput) return;

    const query = searchInput.value.toLowerCase().trim();
    const activeTabPane = document.querySelector('.tab-content .tab-pane.active');
    if (!activeTabPane) return;

    const blocks = activeTabPane.querySelectorAll('.widget-block');
    const noResultsMsg = activeTabPane.querySelector('.no-results-msg');
    let visibleCount = 0;

    blocks.forEach(block => {
        const searchText = block.getAttribute('data-search') || '';
        if (searchText.includes(query)) {
            block.classList.remove('d-none');
            visibleCount++;
        } else {
            block.classList.add('d-none');
        }
    });

    if (noResultsMsg) {
        noResultsMsg.classList.toggle('d-none', visibleCount !== 0 || query === '');
    }
}

// Автосброс строки поиска при переключении табов ролей
document.body.addEventListener('shown.bs.tab', function (event) {
    if (event.target.closest('#top-tab')) {
        const searchInput = document.getElementById('widgetSearchInput');
        if (searchInput) {
            searchInput.value = '';
            filterWidgets(); 
        }
    }
});
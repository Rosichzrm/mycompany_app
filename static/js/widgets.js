/* static/js/widgets.js */

/**
 * ИНТЕРАКТИВНАЯ ФИЛЬТРАЦИЯ ВИДЖЕТОВ ПАНЕЛИ
 * Сканирует блоки во вкладке активной роли и скрывает несовпадающие с поисковым запросом.
 */
function filterWidgets() {
    const searchInput = document.getElementById('widgetSearchInput');
    if (!searchInput) return;

    // Приводим запрос к нижнему регистру и очищаем от лишних пробелов по краям
    const query = searchInput.value.toLowerCase().trim();
    
    // Ищем контейнер виджетов строго внутри текущей активной вкладки роли
    const activeTabPane = document.querySelector('.tab-content .tab-pane.active');
    if (!activeTabPane) return;

    const blocks = activeTabPane.querySelectorAll('.widget-block');
    const noResultsMsg = activeTabPane.querySelector('.no-results-msg');
    let visibleCount = 0;

    blocks.forEach(block => {
        // Извлекаем заранее подготовленный поисковый тег из атрибута data-search
        const searchText = block.getAttribute('data-search') || '';
        
        if (searchText.includes(query)) {
            block.classList.remove('d-none');
            visibleCount++;
        } else {
            block.classList.add('d-none');
        }
    });

    // Динамически переключаем видимость заглушки "Ничего не найдено"
    if (noResultsMsg) {
        noResultsMsg.classList.toggle('d-none', visibleCount !== 0 || query === '');
    }
}

/**
 * ИНИЦИАЛИЗАЦИЯ СЛУШАТЕЛЕЙ ДЛЯ КОНСТРУКТОРА ЗОН
 * htmx.onLoad гарантирует, что события привяжутся заново при любом AJAX-обновлении контента.
 */
htmx.onLoad(function(target) {
    const searchInput = document.getElementById('widgetSearchInput');
    
    if (searchInput) {
        // Навешиваем слушатель ввода символов (input) напрямую через JS
        searchInput.removeEventListener('input', filterWidgets); // Защита от дублирования слушателей
        searchInput.addEventListener('input', filterWidgets);
    }
});

/**
 * ГЛОБАЛЬНЫЙ АВТОСБРОС ПОИСКОВОЙ СТРОКИ
 * Полностью очищает инпут и восстанавливает видимость блоков при переключении между ролями.
 */
document.body.addEventListener('shown.bs.tab', function(event) {
    // Проверяем, что клик произошел по вкладке верхнего ролевого меню
    if (event.target && event.target.closest('#top-tab')) {
        const searchInput = document.getElementById('widgetSearchInput');
        if (searchInput) {
            searchInput.value = ''; // Сбрасываем текст
            filterWidgets();       // Возвращаем сетку виджетов в исходное состояние
        }
    }
});
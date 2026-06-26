/**
 * =========================================================================
 * 1. УТИЛИТЫ И НАВИГАЦИЯ
 * =========================================================================
 */

// Функция подсветки активного пункта меню
function updateActiveMenu() {
    const currentPath = window.location.pathname;
    
    // Собираем все ссылки и сортируем их от самых длинных к самым коротким
    const links = Array.from(document.querySelectorAll('.nav-link'))
        .filter(link => link.getAttribute('href'))
        .sort((a, b) => b.getAttribute('href').length - a.getAttribute('href').length);

    let foundActive = false;

    links.forEach(link => {
        const href = link.getAttribute('href');
        link.classList.remove('active');

        if (foundActive) return;

        // Точное совпадение или совпадение по корню структуры URL
        if (currentPath === href || 
           (href !== '/' && href !== '/dashboard' && currentPath.startsWith(href + '/')) ||
           (currentPath.startsWith('/admin/manage') && href === '/dashboard/manage')) {
            
            link.classList.add('active');
            foundActive = true;
        }
    });

    // Если ничего специфичного не подошло, а мы на главной
    if (!foundActive && (currentPath === '/' || currentPath === '/dashboard')) {
        const homeLink = document.querySelector('.nav-link[href="/dashboard"]') || document.querySelector('.nav-link[href="/"]');
        if (homeLink) homeLink.classList.add('active');
    }
}

/**
 * =========================================================================
 * 2. УПРАВЛЕНИЕ МАТРИЦЕЙ ВИДЖЕТОВ (ПОИСК И ФИЛЬТРАЦИЯ)
 * =========================================================================
 */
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
        if (visibleCount === 0 && query !== '') {
            noResultsMsg.classList.remove('d-none');
        } else {
            noResultsMsg.classList.add('d-none');
        }
    }
}

/**
 * =========================================================================
 * 3. ИНИЦИАЛИЗАЦИЯ DOM И СТАТИЧЕСКИЕ СОБЫТИЯ
 * =========================================================================
 */
document.addEventListener('DOMContentLoaded', function() {
    updateActiveMenu();

    // Анимация кнопок при клике
    document.querySelectorAll('.btn').forEach(btn => {
        btn.addEventListener('click', function() {
            this.style.transform = 'scale(0.98)';
            setTimeout(() => this.style.transform = 'scale(1)', 100);
        });
    });
	
    // Логика переключения удаления складов
    const warehouseSelect = document.getElementById('warehouse-select');
    const btnRequestDelete = document.getElementById('btn-request-delete');

    if (warehouseSelect && btnRequestDelete) {
        warehouseSelect.addEventListener('change', function() {
            btnRequestDelete.setAttribute('hx-get', '/warehouses/delete-request-modal/' + this.value);
            htmx.process(btnRequestDelete);
        });
    }

    // Первичная плавная инициализация тоста (если он уже прилетел от сервера при рендере)
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.style.transform = 'translateX(0)'; }, 50);
        setTimeout(() => { closeToast(); }, 4000);
    }
});

// Хелпер закрытия тоста
function closeToast() {
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.remove(); }, 300);
    }
}
/**
 * =========================================================================
 * 4. ДИНАМИЧЕСКИЕ СОБЫТИЯ И ИНТЕГРАЦИЯ С HTMX
 * =========================================================================
 */

// Перехват событий рендеринга HTMX
document.body.addEventListener('htmx:afterSwap', function(evt) {
    
    // А. Управление модальными окнами и их размерами
    const modalTargets = ["modals-here", "modal-content", "modal-content-target"];

    if (modalTargets.includes(evt.detail.target.id)) {
        const modalElement = document.getElementById('modals-here');
        
        if (modalElement) {
            const dialog = modalElement.querySelector('.modal-dialog');
            if (dialog) {
                const requestUrl = evt.detail.xhr.responseURL || "";
                if (requestUrl.includes("delete-request-modal")) {
                    dialog.classList.remove('modal-sm');
                    dialog.classList.add('modal-xl'); 
                } else {
                    dialog.classList.remove('modal-xl');
                }
            }

            let modal = bootstrap.Modal.getInstance(modalElement);
            if (!modal) {
                modal = new bootstrap.Modal(modalElement, {
                    backdrop: 'static', 
                    keyboard: true
                });
            }
            modal.show();
        }
    }

    // Б. Автоматическая обработка новых тостов, вставленных через HTMX
    const toast = document.getElementById("toast-notification");
    if (toast && !toast.dataset.initialized) {
        toast.dataset.initialized = "true";
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.opacity = "0";
        toast.style.transform = "translateX(100px)";
        
        setTimeout(() => {
            toast.style.opacity = "1";
            toast.style.transform = "translateX(0)";
        }, 20);

        setTimeout(() => {
            toast.style.opacity = "0";
            toast.style.transform = "translateX(100px)";
            setTimeout(() => { toast.remove(); }, 400);
        }, 4000);
    }

    // В. Обновление подсветки меню при динамической смене URL
    updateActiveMenu();
});

// Автоматический сброс строки поиска виджетов при смене вкладок ролей Bootstrap
document.body.addEventListener('shown.bs.tab', function (event) {
    if (event.target.closest('#top-tab')) {
        const searchInput = document.getElementById('widgetSearchInput');
        if (searchInput) {
            searchInput.value = '';
            filterWidgets(); 
        }
    }
});

// Мягкая очистка контента модалки после закрытия
document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        const modalContent = document.getElementById('modal-content');
        if (modalContent) { 
            modalContent.innerHTML = ''; 
        }
    }
});

/**
 * =========================================================================
 * 5. КАСТОМНЫЕ ТРИГГЕРЫ СЕРВЕРА (HX-Trigger)
 * =========================================================================
 */

// Закрытие окон по сигналу "closeModal"
document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) { 
        modal.hide(); 
    }
});

// Обновление таблицы проектов
document.body.addEventListener('updateProjectList', function() {
    htmx.ajax('GET', '/pto/projects/table', {target:'#projects-table'});
});

// Перезагрузка страницы списков складов
document.body.addEventListener('updateWarehouseLists', function() {
    window.location.reload();
});

// Автоматическое обновление центра задач
document.body.addEventListener('updateTaskCenter', function() {
    const taskContainer = document.getElementById('pending-requests-container');
    if (taskContainer) {
        htmx.ajax('GET', '/admin/departments', { target: '#pending-requests-container' }); 
    } else {
        window.location.reload();
    }
});

// Удаление пустой строки таблицы инвентаризации
document.body.addEventListener('removeEmptyRow', function() {
    const emptyRow = document.getElementById('empty-inventory-row');
    if (emptyRow) { emptyRow.remove(); }
});

/**
 * =========================================================================
 * 6. РАСШИРЕНИЯ HTMX (EXTENSIONS)
 * =========================================================================
 */

// Поддержка корректной отправки JSON структур в бэкенд FastAPI (Pydantic-совместимый)
htmx.defineExtension('json-enc', {
    onEvent: function (name, evt) {
        if (name === "htmx:configRequest") {
            evt.detail.headers['Content-Type'] = 'application/json';
        }
    },
    encodeParameters: function (xhr, parameters, elt) {
        xhr.overrideMimeType('application/json');
        
        // Если внутри параметров есть подготовленная строка массива комиссий, парсим её обратно в массив
        if (parameters['commission_ids'] && typeof parameters['commission_ids'] === 'string') {
            try {
                parameters['commission_ids'] = JSON.parse(parameters['commission_ids']);
            } catch(e) {}
        }
        
        // Приводим ID склада к Integer, чтобы Pydantic не ругался на строку
        if (parameters['warehouse_id']) {
            parameters['warehouse_id'] = parseInt(parameters['warehouse_id'], 10);
        }
        
        return JSON.stringify(parameters);
    }
});
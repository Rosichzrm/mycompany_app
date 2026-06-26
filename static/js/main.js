// Подсветка меню
function updateActiveMenu() {
    const currentPath = window.location.pathname;
    const links = Array.from(document.querySelectorAll('.nav-link'))
        .filter(link => link.getAttribute('href'))
        .sort((a, b) => b.getAttribute('href').length - a.getAttribute('href').length);

    let foundActive = false;
    links.forEach(link => {
        const href = link.getAttribute('href');
        link.classList.remove('active');
        if (foundActive) return;

        if (currentPath === href || 
           (href !== '/' && href !== '/dashboard' && currentPath.startsWith(href + '/')) ||
           (currentPath.startsWith('/admin/manage') && href === '/dashboard/manage')) {
            link.classList.add('active');
            foundActive = true;
        }
    });

    if (!foundActive && (currentPath === '/' || currentPath === '/dashboard')) {
        const homeLink = document.querySelector('.nav-link[href="/dashboard"]') || document.querySelector('.nav-link[href="/"]');
        if (homeLink) homeLink.classList.add('active');
    }
}

// Инициализация общих элементов
document.addEventListener('DOMContentLoaded', function() {
    if (typeof updateActiveMenu === 'function') {
        updateActiveMenu();
    }

    // Анимация кнопок
    // document.querySelectorAll('.btn').forEach(btn => {
        // btn.addEventListener('click', function() {
            // this.style.transform = 'scale(0.98)';
            // setTimeout(() => this.style.transform = 'scale(1)', 100);
        // });
    // });

    // Первичный тост
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.style.transform = 'translateX(0)'; }, 50);
        setTimeout(() => { closeToast(); }, 4000);
    }
});

function closeToast() {
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.remove(); }, 300);
    }
}

/**
 * =========================================================================
 * ГЛОБАЛЬНЫЕ СОБЫТИЯ HTMX (ФИКС: Обернули код обратно в addEventListener)
 * =========================================================================
 */
document.body.addEventListener('htmx:afterSwap', function(evt) {
    
    // А. Управление модальными окнами и их размерами
    const modalTargets = ["modals-here", "modal-content", "modal-content-target"];

    // Безопасная проверка: выполняем код модалок только если цель совпадает
    if (evt.detail && evt.detail.target && modalTargets.includes(evt.detail.target.id)) {
        const modalElement = document.getElementById('modals-here');
        
        if (modalElement) {
            const dialog = modalElement.querySelector('.modal-dialog');
            if (dialog) {
                const requestUrl = evt.detail.xhr ? evt.detail.xhr.responseURL : "";
                
                // Фикс размера окон
                if (requestUrl && requestUrl.includes("delete-request-modal")) {
                    dialog.classList.remove('modal-sm');
                    dialog.classList.add('modal-xl'); 
                } else {
                    // Восстанавливаем стандартный размер для окон добавления и ОТКЛОНЕНИЯ заявки
                    dialog.classList.remove('modal-xl');
                }
            }

            // ИНИЦИАЛИЗАЦИЯ И ВЫВОД ОКНА НА ЭКРАН (Решает баг с темным экраном)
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

    // Б. Обработка динамических тостов, вставленных через HTMX
    const toast = document.getElementById("toast-notification");
    if (toast && !toast.dataset.initialized) {
        toast.dataset.initialized = "true";
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.opacity = "0";
        toast.style.transform = "translateX(100px)";
        setTimeout(() => { toast.style.opacity = "1"; toast.style.transform = "translateX(0)"; }, 20);
        setTimeout(() => { toast.style.opacity = "0"; toast.style.transform = "translateX(100px)"; setTimeout(() => { toast.remove(); }, 400); }, 4000);
    }

    if (typeof updateActiveMenu === 'function') {
        updateActiveMenu();
    }
});

document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        const modalContent = document.getElementById('modal-content');
        if (modalContent) modalContent.innerHTML = ''; 
    }
});

document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) modal.hide(); 
});

// Расширение JSON
// Поддержка отправки валидного JSON в бэкенд FastAPI (Pydantic-совместимый)
htmx.defineExtension('json-enc', {
    onEvent: function (name, evt) {
        if (name === "htmx:configRequest") {
            evt.detail.headers['Content-Type'] = 'application/json';
        }
    },
    encodeParameters: function (xhr, parameters, elt) {
        xhr.overrideMimeType('application/json');
        
        // Разбор массивов комиссий (сохранено из вашей старой логики)
        if (parameters['commission_ids'] && typeof parameters['commission_ids'] === 'string') {
            try { parameters['commission_ids'] = JSON.parse(parameters['commission_ids']); } catch(e) {}
        }
        
        // АППАРАТНОЕ ПРИВЕДЕНИЕ ТИПОВ: Конвертируем строки "1", "2" в числа 1, 2
        if (parameters['warehouse_id']) {
            parameters['warehouse_id'] = parseInt(parameters['warehouse_id'], 10);
        }
        if (parameters['target_warehouse_id']) {
            parameters['target_warehouse_id'] = parseInt(parameters['target_warehouse_id'], 10);
        }

        // Заменяем пустые строки на null, чтобы не ломать Optional-поля в Pydantic
        Object.keys(parameters).forEach(key => {
            if (parameters[key] === "" || parameters[key] === undefined) {
                parameters[key] = null;
            }
        });
        
        return JSON.stringify(parameters);
    }
});
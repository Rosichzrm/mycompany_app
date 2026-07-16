// 1. Функция подсветки меню (вынесена отдельно)
function updateActiveMenu() {
    const currentPath = window.location.pathname;
    
    // 1. Собираем все ссылки и сортируем их от самых длинных к самым коротким
    // Это важно, чтобы сначала проверялся путь "/dashboard/manage", а только потом "/dashboard"
    const links = Array.from(document.querySelectorAll('.nav-link'))
        .filter(link => link.getAttribute('href'))
        .sort((a, b) => b.getAttribute('href').length - a.getAttribute('href').length);

    let foundActive = false;

    links.forEach(link => {
        const href = link.getAttribute('href');
        link.classList.remove('active'); // Сбрасываем старый active

        if (foundActive) return; // Если уже нашли более точное совпадение, остальные пропускаем

        // Точное совпадение или совпадение по корню структуры URL (например, карточка внутри подраздела)
        if (currentPath === href || 
           (href !== '/' && href !== '/dashboard' && currentPath.startsWith(href + '/')) ||
           (currentPath.startsWith('/admin/manage') && href === '/dashboard/manage')) { // Костыль для вашей смены префиксов /admin и /dashboard
            
            link.classList.add('active');
            foundActive = true; // Фиксируем, что самый точный пункт меню уже подсвечен
        }
    });

    // Если ничего специфичного не подошло, а мы на главной
    if (!foundActive && (currentPath === '/' || currentPath === '/dashboard')) {
        const homeLink = document.querySelector('.nav-link[href="/dashboard"]') || document.querySelector('.nav-link[href="/"]');
        if (homeLink) homeLink.classList.add('active');
    }
}

// 2. Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', function() {
    updateActiveMenu();

    // Анимация кнопок
    document.querySelectorAll('.btn').forEach(btn => {
        btn.addEventListener('click', function() {
            this.style.transform = 'scale(0.98)';
            setTimeout(() => this.style.transform = 'scale(1)', 100);
        });
    });
	
	const warehouseSelect = document.getElementById('warehouse-select');
	const btnRequestDelete = document.getElementById('btn-request-delete');

	if (warehouseSelect && btnRequestDelete) {
		warehouseSelect.addEventListener('change', function() {
			// Убран префикс /materials, чтобы путь вел точно на роут @router.get("/warehouses/delete-request-modal/{warehouse_id}")
			btnRequestDelete.setAttribute('hx-get', '/warehouses/delete-request-modal/' + this.value);
			// Информируем HTMX, что атрибуты кнопки обновились
			htmx.process(btnRequestDelete);
		});
	}
});

// 3. Работа с модальными окнами, ликвидацией и уведомлениями (HTMX)
document.body.addEventListener('htmx:afterSwap', function(evt) {
    
    // А. УПРАВЛЕНИЕ МОДАЛЬНЫМИ ОКНАМИ (Фикс для ликвидации и размера окон - Пункты 5 и 17)
	const modalTargets = ["modals-here", "modal-content", "modal-content-target"];

	if (modalTargets.includes(evt.detail.target.id)) {
		// Находим родительский каркас модалки
		const modalElement = document.getElementById('modals-here');
		
		if (modalElement) {
			// Динамический фикс размера
			const dialog = modalElement.querySelector('.modal-dialog');
			if (dialog) {
				// Самый надежный способ: смотрим на URL, с которого пришел ответ от сервера
				const requestUrl = evt.detail.xhr.responseURL || "";
				// Если в адресе запроса есть "delete-request-modal", делаем окно большим
				if (requestUrl.includes("delete-request-modal")) {
					dialog.classList.remove('modal-sm');
					dialog.classList.add('modal-xl'); // Огромное окно для ликвидации
				} else {
					// Для всех остальных окон (включая создание склада /warehouses/new) возвращаем стандартный размер
					dialog.classList.remove('modal-xl');
				}
			}

			// Инициализируем и открываем строго родительский контейнер окна
			let modal = bootstrap.Modal.getInstance(modalElement);
			if (!modal) {
				modal = new bootstrap.Modal(modalElement, {
					backdrop: 'static', 
					keyboard: true
				};
			}
			modal.show();
		}
	}

    // Б. АВТОМАТИЧЕСКОЕ ПЛАВНОЕ СКРЫТИЕ ТОСТОВ (Пункт 1)
    const toast = document.getElementById("toast-notification");
    if (toast) {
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
            
            setTimeout(() => {
                toast.remove();
            }, 400);
        }, 4000);
    }

    // В. ОБНОВЛЕНИЕ МЕНЮ ПРИ СМЕНЕ URL
    updateActiveMenu();
});

// 4. Мягкая очистка после закрытия
document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        const modalContent = document.getElementById('modal-content');
        if (modalContent) { 
            modalContent.innerHTML = ''; 
        }
    }
});

// 5. Закрытие по триггеру от сервера (HX-Trigger: closeModal)
document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) { 
        modal.hide(); 
    }
});

document.body.addEventListener('updateProjectList', function() {
    htmx.ajax('GET', '/pto/projects/table', {target:'#projects-table'});
});

document.body.addEventListener('updateWarehouseLists', function() {
    // Перезагружаем страницу, чтобы обновить селекторы складов в форме ТМЦ
    window.location.reload();
});
// 7. Плавное появление и автоматическое плавное скрытие через 4 секунды
// Плавное появление
setTimeout(() => {
	const toast = document.getElementById('toast-notification');
	if (toast) toast.style.transform = 'translateX(0)';
}, 50);

// Автоматическое плавное скрытие через 4 секунды
setTimeout(() => { closeToast(); }, 4000);

function closeToast() {
	const toast = document.getElementById('toast-notification');
	if (toast) {
		toast.style.transform = 'translateX(120%)';
		setTimeout(() => { toast.remove(); }, 300);
	}
}

// Автоматическое обновление списка задач
document.body.addEventListener('updateTaskCenter', function() {
    // Находим контейнер списка заявок на согласование
    const taskContainer = document.getElementById('pending-requests-container');
    if (taskContainer) {
        // Заставляем HTMX незаметно запросить свежую таблицу заявок у сервера
        htmx.ajax('GET', '/admin/departments', { target: '#pending-requests-container' }); 
        // Замените '/admin/departments' на URL эндпоинта, который рендерит ваш список задач/заявок
    } else {
        // Если админ сидит на другой странице, просто покажем тост или обновим экран
        window.location.reload();
    }
});

// Добавьте этот код в static/js/main.js для поддержки отправки JSON через HTMX (hx-ext="json-enc")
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

// ГЛОБАЛЬНЫЙ СЛУШАТЕЛЬ ТРИГГЕРОВ HTMX (Добавьте в конец файла main.js)
document.body.addEventListener('removeEmptyRow', function() {
    const emptyRow = document.getElementById('empty-inventory-row');
    if (emptyRow) { emptyRow.remove(); }
});
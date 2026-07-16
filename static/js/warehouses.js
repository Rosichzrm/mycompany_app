/* static/js/warehouses.js */

/**
 * =========================================================================
 * ИНИЦИАЛИЗАЦИЯ И СИНХРОНИЗАЦИЯ СЕЛЕКТОРОВ СКЛАДОВ
 * =========================================================================
 */
htmx.onLoad(function(target) {
    const warehouseSelect = document.getElementById('warehouse-select');
    const btnRequestDelete = document.getElementById('btn-request-delete');
    
    if (warehouseSelect && btnRequestDelete) {
        // Навешиваем слушатель на изменение выбранного склада в drop-down списке
        warehouseSelect.addEventListener('change', function(event) {
            // Предотвращаем любое всплытие события вверх по DOM-дереву к форме
            event.stopPropagation();
            
            // Динамически подменяем hx-get атрибут у кнопки, подставляя актуальный ID склада
            btnRequestDelete.setAttribute('hx-get', '/warehouses/delete-request-modal/' + this.value);
            
            // Важно: переинициализируем кнопку в HTMX, чтобы он увидел новый адрес запроса
            htmx.process(btnRequestDelete);
        });
    }
});

/**
 * =========================================================================
 * ОБРАБОТЧИКИ КАСТОМНЫХ ТРИГГЕРОВ БЭКЕНДА (HX-Trigger)
 * =========================================================================
 */

/**
 * Триггер: updateProjectList
 * Срабатывает после успешного добавления, изменения или удаления проекта ПТО.
 */
document.body.addEventListener('updateProjectList', function() {
    htmx.ajax('GET', '/pto/projects/table', { target: '#projects-table' });
});

/**
 * Триггер: updateWarehouseLists
 * Срабатывает, когда структура складов изменилась (например, при одобрении).
 */
document.body.addEventListener('updateWarehouseLists', function() {
    window.location.reload();
});

/**
 * Триггер: updateTaskCenter
 * Срабатывает при изменении статусов заявок на согласование или задач в СЭД.
 */
document.body.addEventListener('updateTaskCenter', function() {
    const taskContainer = document.getElementById('pending-requests-container');
    
    if (taskContainer) {
        // СТРОГИЙ ФИКС: Вызываем наш новый, безопасный и оптимизированный эндпоинт полинга Таск-центра,
        // полностью исключая хардкод-литералы и ошибки 404!
        htmx.ajax('GET', '/dashboard/tasks/refresh', { target: '#pending-requests-container' });
    } else {
        // Если администратор находится на другой странице, аккуратно обновляем экран целиком
        window.location.reload();
    }
});

/**
 * Триггер: removeEmptyRow
 * Срабатывает в процессе инвентаризации при добавлении первой реальной позиции.
 */
document.body.addEventListener('removeEmptyRow', function() {
    const emptyRow = document.getElementById('empty-inventory-row');
    if (emptyRow) {
        emptyRow.remove();
    }
});

/**
 * Триггер: showArchiveToast
 * Срабатывает, когда кладовщик вводит имя архивного склада в форму.
 */
document.body.addEventListener('showArchiveToast', function() {
    // Проверяем, нет ли уже открытого тоста, чтобы не плодить дубликаты
    if (document.getElementById('toast-notification')) return;
    
    const toastHTML = `
    <div id="toast-notification" class="alert alert-warning d-flex align-items-center position-fixed border-0 shadow" 
         style="top: 20px; right: 20px; z-index: 9999; min-width: 300px; border-radius: 8px; transition: all 0.4s ease;">
        <i class="bi bi-archive-fill text-warning fs-5 me-2"></i>
        <div>
            <strong class="d-block text-dark small">Системное уведомление</strong>
            <span class="text-muted small">Объект найден в архиве. Запущена форма восстановления.</span>
        </div>
    </div>
    `;
    
    document.body.insertAdjacentHTML('beforeend', toastHTML);
    
    // Вызываем плавное скрытие и автоматическое удаление тоста из DOM через 4 секунды
    setTimeout(() => {
        const toast = document.getElementById('toast-notification');
        if (toast) {
            toast.style.transform = 'translateX(120%)';
            setTimeout(() => toast.remove(), 300);
        }
    }, 4000);
});